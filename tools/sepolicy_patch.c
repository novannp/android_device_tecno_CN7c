/*
 * Minimal stock-sepolicy patcher for the CN7c recovery hybrid.
 *
 * The stock recovery policy has no allow rule for recovery ->
 * block_device:blk_file, so TWRP's BLKGETSIZE64 ioctl fails and every
 * partition is shown as 0MB.  This tool reads the stock binary policy,
 * adds the block-device permissions TWRP needs, and writes it back.  It
 * intentionally does not touch the init/domain rules, keeping the stock
 * init boot path unchanged.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <sepol/policydb/policydb.h>
#include <sepol/policydb/symtab.h>
#include <sepol/policydb/hashtab.h>
#include <sepol/policydb/avtab.h>
#include <sepol/policydb/ebitmap.h>

static symtab_datum_t *lookup(symtab_t *s, const char *name)
{
    return (symtab_datum_t *)hashtab_search(s->table, (hashtab_key_t)name);
}

static uint32_t perm_mask(class_datum_t *cd, const char *const *names,
                          size_t count)
{
    uint32_t mask = 0;
    for (size_t i = 0; i < count; i++) {
        perm_datum_t *pd = (perm_datum_t *)hashtab_search(
            cd->permissions.table, (hashtab_key_t)names[i]);
        if (!pd && cd->comdatum)
            pd = (perm_datum_t *)hashtab_search(
                cd->comdatum->permissions.table, (hashtab_key_t)names[i]);
        if (!pd) {
            fprintf(stderr, "warning: class %s has no permission %s\n",
                    cd->s.value ? "" : "", names[i]);
            continue;
        }
        if (pd->s.value == 0 || pd->s.value > 32) {
            fprintf(stderr, "warning: permission %s has bad value %u\n",
                    names[i], pd->s.value);
            continue;
        }
        mask |= (uint32_t)1u << (pd->s.value - 1);
    }
    return mask;
}

static int add_allow(policydb_t *p, const char *sname, const char *tname,
                     const char *cname, const char *const *perms,
                     size_t nperms)
{
    type_datum_t *st = (type_datum_t *)lookup(&p->p_types, sname);
    type_datum_t *tt = (type_datum_t *)lookup(&p->p_types, tname);
    class_datum_t *cd = (class_datum_t *)lookup(&p->p_classes, cname);
    if (!st || !tt || !cd) {
        fprintf(stderr, "missing symbol: %s %s %s\n", sname, tname, cname);
        return -1;
    }
    uint32_t mask = perm_mask(cd, perms, nperms);
    if (!mask) {
        fprintf(stderr, "no permission bits for %s %s %s\n",
                sname, tname, cname);
        return -1;
    }

    avtab_key_t key = {
        .source_type = (uint16_t)st->s.value,
        .target_type = (uint16_t)tt->s.value,
        .target_class = (uint16_t)cd->s.value,
        .specified = AVTAB_ALLOWED,
    };
    avtab_datum_t *old = avtab_search(&p->te_avtab, &key);
    if (old) {
        old->data |= mask;
        printf("updated %s -> %s:%s mask=0x%08x -> 0x%08x\n",
               sname, tname, cname, mask, old->data);
        return 0;
    }
    avtab_datum_t datum = { .data = mask };
    if (avtab_insert(&p->te_avtab, &key, &datum) != 0) {
        fprintf(stderr, "avtab_insert failed for %s -> %s:%s\n",
                sname, tname, cname);
        return -1;
    }
    printf("added %s -> %s:%s mask=0x%08x\n", sname, tname, cname, mask);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 3) {
        fprintf(stderr, "usage: %s stock_sepolicy patched_sepolicy\n", argv[0]);
        return 2;
    }

    FILE *in = fopen(argv[1], "rb");
    if (!in) {
        perror(argv[1]);
        return 1;
    }
    policydb_t p;
    policydb_init(&p);
    policy_file_t pf;
    policy_file_init(&pf);
    pf.type = PF_USE_STDIO;
    pf.fp = in;
    if (policydb_read(&p, &pf, 0) != 0) {
        fprintf(stderr, "policydb_read failed\n");
        fclose(in);
        return 1;
    }
    fclose(in);

    const char *const block_perms[] = {
        "ioctl", "open", "read", "write", "getattr", "setattr"
    };
    const char *const file_perms[] = {
        "ioctl", "open", "read", "write", "getattr", "setattr"
    };
    const char *const dir_perms[] = {
        "ioctl", "create", "open", "read", "write", "getattr", "setattr",
        "mounton", "search", "add_name", "remove_name"
    };
    /*
     * "entrypoint" is checked against the target domain (recovery) when init
     * execs a vendor/keystore binary with seclabel u:r:recovery:s0.  The
     * stock policy only grants the entrypoint for init's own recovery binary,
     * so every TEE/keystore executable needs it too or init's execve fails
     * with EACCES and the service restarts forever.  "map" is needed to mmap
     * the vendor .so files into the recovery process.
     */
    const char *const exec_perms[] = {
        "open", "read", "getattr", "execute", "entrypoint", "map"
    };
    /*
     * /system/bin/servicemanager is labeled servicemanager_exec, not
     * system_file.  Running it with seclabel u:r:recovery:s0 requires the
     * recovery domain to use it as an entrypoint; otherwise init's execve
     * fails and the cn7c-servicemanager service restarts forever.
     */
    const char *const exec_entry_perms[] = {
        "open", "read", "getattr", "execute", "entrypoint", "map"
    };
    const char *const lnk_perms[] = {"open", "read", "getattr"};
    if (add_allow(&p, "recovery", "block_device", "blk_file",
                  block_perms, sizeof(block_perms) / sizeof(block_perms[0])) ||
        add_allow(&p, "recovery", "block_device", "chr_file",
                  block_perms, sizeof(block_perms) / sizeof(block_perms[0])) ||
        add_allow(&p, "recovery", "rootfs", "dir",
                  dir_perms, sizeof(dir_perms) / sizeof(dir_perms[0])) ||
        add_allow(&p, "recovery", "rootfs", "file",
                  file_perms, sizeof(file_perms) / sizeof(file_perms[0])) ||
        add_allow(&p, "recovery", "vendor_file", "dir",
                  dir_perms, sizeof(dir_perms) / sizeof(dir_perms[0])) ||
        add_allow(&p, "recovery", "vendor_file", "lnk_file",
                  lnk_perms, sizeof(lnk_perms) / sizeof(lnk_perms[0])) ||
        add_allow(&p, "recovery", "persist_data_file", "dir",
                  dir_perms, sizeof(dir_perms) / sizeof(dir_perms[0])) ||
        add_allow(&p, "recovery", "persist_data_file", "file",
                  file_perms, sizeof(file_perms) / sizeof(file_perms[0])) ||
        add_allow(&p, "recovery", "hal_keymint_default_exec", "file",
                  exec_perms, sizeof(exec_perms) / sizeof(exec_perms[0])) ||
        add_allow(&p, "recovery", "hal_gatekeeper_default_exec", "file",
                  exec_perms, sizeof(exec_perms) / sizeof(exec_perms[0])) ||
        add_allow(&p, "recovery", "tee_exec", "file",
                  exec_perms, sizeof(exec_perms) / sizeof(exec_perms[0])) ||
        add_allow(&p, "recovery", "tee_device", "chr_file",
                  block_perms, sizeof(block_perms) / sizeof(block_perms[0])) ||
        add_allow(&p, "recovery", "vendor_block_device", "blk_file",
                  block_perms, sizeof(block_perms) / sizeof(block_perms[0])) ||
        add_allow(&p, "recovery", "persist_block_device", "blk_file",
                  block_perms, sizeof(block_perms) / sizeof(block_perms[0])) ||
        add_allow(&p, "recovery", "sysfs", "file",
                  file_perms, sizeof(file_perms) / sizeof(file_perms[0])) ||
        add_allow(&p, "recovery", "sysfs", "lnk_file",
                  lnk_perms, sizeof(lnk_perms) / sizeof(lnk_perms[0])) ||
        add_allow(&p, "recovery", "dm_device", "blk_file",
                  block_perms, sizeof(block_perms) / sizeof(block_perms[0])) ||
        add_allow(&p, "recovery", "block_device", "dir",
                  dir_perms, sizeof(dir_perms) / sizeof(dir_perms[0]))) {
        policydb_destroy(&p);
        return 1;
    }

    /*
     * TWRP needs to walk /metadata/vold/metadata_encryption to read the
     * metadata key, and it creates /etc/mtab after mounting.  The stock
     * recovery policy has no rule for either.
     */
    const char *const vold_dir_perms[] = {"open", "read", "getattr", "search"};
    const char *const vold_file_perms[] = {"open", "read", "getattr"};
    const char *const lnk_create_perms[] = {
        "create", "open", "read", "getattr", "setattr"
    };
    if (add_allow(&p, "recovery", "vold_metadata_file", "dir",
                  vold_dir_perms, sizeof(vold_dir_perms) / sizeof(vold_dir_perms[0])) ||
        add_allow(&p, "recovery", "vold_metadata_file", "file",
                  vold_file_perms, sizeof(vold_file_perms) / sizeof(vold_file_perms[0])) ||
        add_allow(&p, "recovery", "rootfs", "lnk_file",
                  lnk_create_perms, sizeof(lnk_create_perms) / sizeof(lnk_create_perms[0]))) {
        policydb_destroy(&p);
        return 1;
    }

    /*
     * Trustonic TEE / keymint bring-up in recovery.
     *
     * The keymint (AIDL, android.hardware.security.keymint@3.0) and
     * gatekeeper services talk to the secure world through libMcClient and
     * the mcDriverDaemon, which live on /vendor.  They are started in the
     * recovery domain (seclabel u:r:recovery:s0), so recovery itself must be
     * allowed to execute the vendor binaries, open the mobicore character
     * devices, read the drbin registry, and register with servicemanager.
     */
    const char *const chr_map_perms[] = {
        "ioctl", "open", "read", "write", "getattr", "setattr", "map"
    };
    const char *const data_file_perms[] = {
        "open", "read", "write", "getattr", "setattr", "create"
    };
    const char *const unix_perms[] = {
        "create", "bind", "listen", "accept", "connect",
        "read", "write", "getattr", "ioctl", "setopt", "getopt", "shutdown"
    };
    const char *const prop_perms[] = {"open", "read", "write", "getattr"};
    /*
     * servicemanager calls BINDER_SET_CONTEXT_MGR, which the binder class
     * checks as set_context_mgr with current_sid() as both source and target.
     * Without it the daemon exits immediately and keymint/gatekeeper can
     * never register.
     */
    const char *const binder_perms[] = {
        "call", "transfer", "impersonate", "set_context_mgr"
    };
    const char *const fd_perms[] = {"use"};
    if (add_allow(&p, "recovery", "mobicore_admin_device", "chr_file",
                  chr_map_perms, sizeof(chr_map_perms) / sizeof(chr_map_perms[0])) ||
        add_allow(&p, "recovery", "mobicore_user_device", "chr_file",
                  chr_map_perms, sizeof(chr_map_perms) / sizeof(chr_map_perms[0])) ||
        add_allow(&p, "recovery", "mobicore_tui_device", "chr_file",
                  chr_map_perms, sizeof(chr_map_perms) / sizeof(chr_map_perms[0])) ||
        add_allow(&p, "recovery", "mobicore_exec", "file",
                  exec_perms, sizeof(exec_perms) / sizeof(exec_perms[0])) ||
        add_allow(&p, "recovery", "mobicore_vendor_file", "file",
                  file_perms, sizeof(file_perms) / sizeof(file_perms[0])) ||
        add_allow(&p, "recovery", "mobicore_vendor_file", "dir",
                  dir_perms, sizeof(dir_perms) / sizeof(dir_perms[0])) ||
        add_allow(&p, "recovery", "vendor_trustonic_prop", "file",
                  prop_perms, sizeof(prop_perms) / sizeof(prop_perms[0])) ||
        add_allow(&p, "recovery", "default_prop", "file",
                  prop_perms, sizeof(prop_perms) / sizeof(prop_perms[0])) ||
        add_allow(&p, "recovery", "vendor_default_prop", "file",
                  prop_perms, sizeof(prop_perms) / sizeof(prop_perms[0])) ||
        add_allow(&p, "recovery", "system_file", "file",
                  exec_perms, sizeof(exec_perms) / sizeof(exec_perms[0])) ||
        add_allow(&p, "recovery", "servicemanager_exec", "file",
                  exec_entry_perms,
                  sizeof(exec_entry_perms) / sizeof(exec_entry_perms[0])) ||
        add_allow(&p, "recovery", "system_file", "lnk_file",
                  lnk_perms, sizeof(lnk_perms) / sizeof(lnk_perms[0])) ||
        add_allow(&p, "recovery", "servicemanager", "binder",
                  binder_perms, sizeof(binder_perms) / sizeof(binder_perms[0])) ||
        add_allow(&p, "recovery", "servicemanager", "fd",
                  fd_perms, sizeof(fd_perms) / sizeof(fd_perms[0])) ||
        add_allow(&p, "recovery", "hwservicemanager", "binder",
                  binder_perms, sizeof(binder_perms) / sizeof(binder_perms[0])) ||
        /*
         * servicemanager is run in the recovery domain (the stock
         * servicemanager domain is an empty stub in this minimal policy), so
         * recovery needs to mmap /dev/binder and to make binder calls to
         * itself: keymint/gatekeeper and servicemanager all run as recovery.
         */
        add_allow(&p, "recovery", "binderfs", "dir",
                  dir_perms, sizeof(dir_perms) / sizeof(dir_perms[0])) ||
        add_allow(&p, "recovery", "binder_device", "chr_file",
                  chr_map_perms, sizeof(chr_map_perms) / sizeof(chr_map_perms[0])) ||
        /*
         * /dev/binder is a symlink (binder_device:lnk_file) to
         * /dev/binderfs/binder.  Following it needs read/getattr on the
         * symlink itself, otherwise servicemanager's open() fails EACCES.
         */
        add_allow(&p, "recovery", "binder_device", "lnk_file",
                  lnk_perms, sizeof(lnk_perms) / sizeof(lnk_perms[0])) ||
        add_allow(&p, "recovery", "recovery", "binder",
                  binder_perms, sizeof(binder_perms) / sizeof(binder_perms[0])) ||
        /*
         * libMcClient talks to mcDriverDaemon over the abstract "#mcdaemon"
         * UNIX socket; both ends run in the recovery domain.
         */
        add_allow(&p, "recovery", "recovery", "unix_stream_socket",
                  unix_perms, sizeof(unix_perms) / sizeof(unix_perms[0])) ||
        /*
         * mcDriverDaemon keeps its per-user registry under
         * /data/vendor/mcRegistry once /data is mounted.
         */
        add_allow(&p, "recovery", "mobicore_data_file", "dir",
                  dir_perms, sizeof(dir_perms) / sizeof(dir_perms[0])) ||
        add_allow(&p, "recovery", "mobicore_data_file", "file",
                  data_file_perms, sizeof(data_file_perms) / sizeof(data_file_perms[0]))) {
        policydb_destroy(&p);
        return 1;
    }

    /*
     * service_manager registration/lookup for the TEE stack.
     *
     * Every service below runs with seclabel u:r:recovery:s0, so the service
     * manager checks "add" against the recovery domain.  keystore2 aborts at
     * startup if any of its add_service() calls is denied, and TWRP's vold
     * needs "find" for keystore2, the AIDL gatekeeper HAL and the keystore
     * authorization service.  keymint also exposes secureclock/sharedsecret/
     * remote-provisioning interfaces from the same binary.
     */
    const char *const svc_perms[] = {"add", "find"};
    const char *const svc_find_perms[] = {"find"};
    const char *const read_file_perms[] = {"open", "read", "getattr"};
    const char *const vendor_map_perms[] = {"open", "read", "getattr", "map"};
    if (add_allow(&p, "recovery", "keystore_exec", "file",
                  exec_perms, sizeof(exec_perms) / sizeof(exec_perms[0])) ||
        add_allow(&p, "recovery", "hal_tee_default_exec", "file",
                  exec_perms, sizeof(exec_perms) / sizeof(exec_perms[0])) ||
        add_allow(&p, "recovery", "keystore2_key_contexts_file", "file",
                  read_file_perms, sizeof(read_file_perms) / sizeof(read_file_perms[0])) ||
        add_allow(&p, "recovery", "vendor_file", "file",
                  vendor_map_perms, sizeof(vendor_map_perms) / sizeof(vendor_map_perms[0])) ||
        add_allow(&p, "recovery", "system_file", "file",
                  vendor_map_perms, sizeof(vendor_map_perms) / sizeof(vendor_map_perms[0])) ||
        add_allow(&p, "recovery", "keystore_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "authorization_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "keystore_maintenance_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "keystore_metrics_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "apc_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "legacykeystore_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "keystore_compat_hal_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "hal_keymint_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "hal_gatekeeper_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "hal_secureclock_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "hal_sharedsecret_service", "service_manager",
                  svc_perms, sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "hal_remotelyprovisionedcomponent_service",
                  "service_manager", svc_perms,
                  sizeof(svc_perms) / sizeof(svc_perms[0])) ||
        add_allow(&p, "recovery", "gatekeeper_service", "service_manager",
                  svc_find_perms, sizeof(svc_find_perms) / sizeof(svc_find_perms[0]))) {
        policydb_destroy(&p);
        return 1;
    }

    /*
     * Diagnostics: let adbd read the logs on /tmp even while the policy is
     * enforcing, and let the recovery-domain recwrap switch SELinux to
     * permissive (the stock recovery domain only has open/read/getattr on
     * selinuxfs, so the "echo 0 > enforce" silently failed and adb shell
     * could not start a shell subprocess).
     */
    const char *const adbd_tmpfs_file[] = {"open", "read", "getattr"};
    const char *const adbd_tmpfs_dir[] = {
        "search", "open", "read", "getattr"
    };
    const char *const selinuxfs_write[] = {"write"};
    if (add_allow(&p, "adbd", "tmpfs", "file",
                  adbd_tmpfs_file, sizeof(adbd_tmpfs_file) / sizeof(adbd_tmpfs_file[0])) ||
        add_allow(&p, "adbd", "tmpfs", "dir",
                  adbd_tmpfs_dir, sizeof(adbd_tmpfs_dir) / sizeof(adbd_tmpfs_dir[0])) ||
        add_allow(&p, "adbd", "rootfs", "file",
                  adbd_tmpfs_file, sizeof(adbd_tmpfs_file) / sizeof(adbd_tmpfs_file[0])) ||
        add_allow(&p, "adbd", "rootfs", "dir",
                  adbd_tmpfs_dir, sizeof(adbd_tmpfs_dir) / sizeof(adbd_tmpfs_dir[0])) ||
        add_allow(&p, "recovery", "selinuxfs", "file",
                  selinuxfs_write, sizeof(selinuxfs_write) / sizeof(selinuxfs_write[0]))) {
        policydb_destroy(&p);
        return 1;
    }

    /*
     * The selinuxfs "enforce" write also performs a security:setenforce
     * check, not just the selinuxfs file write above.  Without this the
     * "echo 0 > /sys/fs/selinux/enforce" in recwrap is silently denied and
     * the recovery keeps running enforcing.
     *
     * The recovery binary's libpixelflinger code cache creates an anonymous
     * executable mapping (memfd/ashmem) whose inode can carry the creating
     * process type.  Allow recovery to execute files labeled recovery.
     */
    const char *const setenforce_perms[] = {"setenforce"};
    const char *const self_exec_perms[] = {"execute"};
    if (add_allow(&p, "recovery", "kernel", "security",
                  setenforce_perms, sizeof(setenforce_perms) / sizeof(setenforce_perms[0])) ||
        add_allow(&p, "recovery", "recovery", "file",
                  self_exec_perms, sizeof(self_exec_perms) / sizeof(self_exec_perms[0]))) {
        policydb_destroy(&p);
        return 1;
    }

    /*
     * Per-domain permissive fallback.  Some stock kernels are built without
     * CONFIG_SECURITY_SELINUX_DEVELOP, so neither init nor recovery can
     * switch the global mode to permissive.  Marking the recovery type
     * permissive in the policy has the same effect for TWRP and for every
     * TEE binary we run with seclabel u:r:recovery:s0, while the rest of the
     * system stays enforcing.
     */
    {
        type_datum_t *rt = (type_datum_t *)lookup(&p.p_types, "recovery");
        if (!rt) {
            fprintf(stderr, "missing type recovery\n");
            policydb_destroy(&p);
            return 1;
        }
        if (ebitmap_set_bit(&p.permissive_map, rt->s.value, 1)) {
            fprintf(stderr, "failed to mark recovery permissive\n");
            policydb_destroy(&p);
            return 1;
        }
        printf("marked recovery permissive (type value %u)\n", rt->s.value);
    }

    /*
     * Let OrangeFox's resetprop write the property area directly.  The direct
     * method mmaps /dev/__properties__ read-write, so recovery needs "map" on
     * the property files; without it every "ro." override fails with -1 and
     * resetprop exits 255.  The area files are labeled with the property type
     * (u:object_r:<name>_prop:s0), so cover every *_prop type in the policy.
     */
    const char *const prop_map_perms[] = {
        "map", "open", "read", "write", "getattr", "setattr"
    };
    const char *const prop_set_perms[] = {"set"};
    if (add_allow(&p, "recovery", "properties_device", "file",
                  prop_map_perms, sizeof(prop_map_perms) / sizeof(prop_map_perms[0])) ||
        add_allow(&p, "recovery", "property_data_file", "file",
                  prop_map_perms, sizeof(prop_map_perms) / sizeof(prop_map_perms[0])) ||
        add_allow(&p, "recovery", "properties_serial", "file",
                  prop_map_perms, sizeof(prop_map_perms) / sizeof(prop_map_perms[0]))) {
        policydb_destroy(&p);
        return 1;
    }
    {
        hashtab_t types = p.p_types.table;
        unsigned int i;
        for (i = 0; i < types->size; i++) {
            hashtab_ptr_t node;
            for (node = types->htable[i]; node; node = node->next) {
                const char *name = (const char *)node->key;
                size_t nlen;
                if (!name)
                    continue;
                nlen = strlen(name);
                if (nlen <= 5 || strcmp(name + nlen - 5, "_prop") != 0)
                    continue;
                if (add_allow(&p, "recovery", name, "file",
                              prop_map_perms,
                              sizeof(prop_map_perms) / sizeof(prop_map_perms[0])))
                    continue;
                add_allow(&p, "recovery", name, "property_service",
                          prop_set_perms,
                          sizeof(prop_set_perms) / sizeof(prop_set_perms[0]));
            }
        }
    }

    /*
     * TWRP opens a NETLINK_KOBJECT_UEVENT socket to follow hotplug events
     * (USB storage, etc).  The hybrid policy has no rule for it, so socket()
     * fails and TWRP logs the misleading "E:uevent not root".
     */
    const char *const nl_perms[] = {
        "create", "bind", "getattr", "setopt", "read", "write"
    };
    if (add_allow(&p, "recovery", "recovery", "netlink_kobject_uevent_socket",
                  nl_perms, sizeof(nl_perms) / sizeof(nl_perms[0]))) {
        policydb_destroy(&p);
        return 1;
    }

    p.unsupported_format = 0;
    FILE *out = fopen(argv[2], "wb");
    if (!out) {
        perror(argv[2]);
        policydb_destroy(&p);
        return 1;
    }
    policy_file_t of;
    policy_file_init(&of);
    of.type = PF_USE_STDIO;
    of.fp = out;
    if (policydb_write(&p, &of) != 0) {
        fprintf(stderr, "policydb_write failed\n");
        fclose(out);
        policydb_destroy(&p);
        return 1;
    }
    fclose(out);
    policydb_destroy(&p);
    return 0;
}
