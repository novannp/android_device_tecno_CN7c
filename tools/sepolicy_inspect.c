/* Inspect the stock Android binary sepolicy with libsepol. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <sepol/policydb/policydb.h>
#include <sepol/policydb/symtab.h>
#include <sepol/policydb/hashtab.h>
#include <sepol/policydb/ebitmap.h>

static symtab_datum_t *lookup(symtab_t *s, const char *name)
{
    return (symtab_datum_t *)hashtab_search(s->table, (hashtab_key_t)name);
}

static void show_av(policydb_t *p, const char *sname, const char *tname,
                    const char *cname)
{
    type_datum_t *st = (type_datum_t *)lookup(&p->p_types, sname);
    type_datum_t *tt = (type_datum_t *)lookup(&p->p_types, tname);
    class_datum_t *cd = (class_datum_t *)lookup(&p->p_classes, cname);
    if (!st || !tt || !cd) {
        printf("av %s -> %s : %s  MISSING\n", sname, tname, cname);
        return;
    }
    avtab_key_t key = {
        .source_type = (uint16_t)st->s.value,
        .target_type = (uint16_t)tt->s.value,
        .target_class = (uint16_t)cd->s.value,
        .specified = AVTAB_ALLOWED,
    };
    avtab_datum_t *d = avtab_search(&p->te_avtab, &key);
    printf("av %s(%u) -> %s(%u) : %s(%u)  allowed=0x%08x",
           sname, st->s.value, tname, tt->s.value, cname, cd->s.value,
           d ? d->data : 0);
    if (d) {
        const char *names[] = {"ioctl", "create", "open", "read", "write",
                               "getattr", "setattr", "mounton", "search",
                               "add_name", "remove_name", "relabelfrom",
                               "relabelto", "entrypoint", "execute",
                               "map", "lock", "append", "unlink", "link",
                               "rename", "swapon", "quotaon", "execmod"};
        printf(" [");
        for (size_t i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
            perm_datum_t *pd = (perm_datum_t *)hashtab_search(
                cd->permissions.table, (hashtab_key_t)names[i]);
            if (!pd && cd->comdatum)
                pd = (perm_datum_t *)hashtab_search(
                    cd->comdatum->permissions.table, (hashtab_key_t)names[i]);
            if (pd && (d->data & (1u << (pd->s.value - 1))))
                printf("%s ", names[i]);
        }
        printf("]");
    }
    printf("\n");
}

int main(int argc, char **argv)
{
    if (argc != 2 && argc != 5) {
        fprintf(stderr, "usage: %s sepolicy [source target class]\n", argv[0]);
        return 2;
    }

    FILE *f = fopen(argv[1], "rb");
    if (!f) {
        perror(argv[1]);
        return 1;
    }

    policydb_t p;
    policydb_init(&p);
    policy_file_t pf;
    policy_file_init(&pf);
    pf.type = PF_USE_STDIO;
    pf.fp = f;
    if (policydb_read(&p, &pf, 0) != 0) {
        fprintf(stderr, "policydb_read failed\n");
        fclose(f);
        return 1;
    }
    fclose(f);

    printf("policyvers=%u policy_type=%u mls=%d\n",
           p.policyvers, p.policy_type, p.mls);

    if (argc >= 5) {
        show_av(&p, argv[2], argv[3], argv[4]);
        policydb_destroy(&p);
        return 0;
    }

    const char *types[] = {"recovery", "block_device", "rootfs", "system_file",
                           "tmpfs", "device", "proc", "sysfs", "shell"};
    for (size_t i = 0; i < sizeof(types) / sizeof(types[0]); i++) {
        type_datum_t *td = (type_datum_t *)lookup(&p.p_types, types[i]);
        if (!td) {
            printf("type %-14s MISSING\n", types[i]);
            continue;
        }
        printf("type %-14s value=%u flavor=%s primary=%u",
               types[i], td->s.value,
               td->flavor == TYPE_ATTRIB ? "attrib" :
               td->flavor == TYPE_ALIAS ? "alias" : "type",
               td->primary);
        if (td->flavor == TYPE_ATTRIB) {
            ebitmap_node_t *n;
            unsigned int bit;
            printf(" members=");
            ebitmap_for_each_positive_bit(&td->types, n, bit) {
                const char *name = (bit < p.p_types.nprim)
                    ? p.p_type_val_to_name[bit] : "?";
                printf("%s ", name ? name : "?");
            }
        }
        printf("\n");
    }

    const char *classes[] = {"blk_file", "dir", "file", "chr_file", "process"};
    const char *perms[] = {"ioctl", "create", "open", "read", "write",
                           "getattr", "setattr", "mounton", "search",
                           "add_name", "remove_name", "relabelfrom",
                           "relabelto", "entrypoint", "execute"};
    for (size_t c = 0; c < sizeof(classes) / sizeof(classes[0]); c++) {
        class_datum_t *cd = (class_datum_t *)lookup(&p.p_classes, classes[c]);
        if (!cd) {
            printf("class %-10s MISSING\n", classes[c]);
            continue;
        }
        printf("class %-10s value=%u common=%s perms:",
               classes[c], cd->s.value, cd->comkey ? cd->comkey : "-");
        for (size_t i = 0; i < sizeof(perms) / sizeof(perms[0]); i++) {
            perm_datum_t *pd = (perm_datum_t *)hashtab_search(
                cd->permissions.table, (hashtab_key_t)perms[i]);
            if (!pd && cd->comdatum)
                pd = (perm_datum_t *)hashtab_search(
                    cd->comdatum->permissions.table, (hashtab_key_t)perms[i]);
            if (pd)
                printf(" %s=%u", perms[i], pd->s.value);
        }
        printf("\n");
    }

    show_av(&p, "recovery", "block_device", "blk_file");
    show_av(&p, "recovery", "rootfs", "dir");
    show_av(&p, "recovery", "system_file", "dir");
    show_av(&p, "recovery", "device", "dir");
    show_av(&p, "recovery", "tmpfs", "dir");
    show_av(&p, "recovery", "tmpfs", "file");
    show_av(&p, "recovery", "rootfs", "file");
    show_av(&p, "recovery", "system_file", "file");
    show_av(&p, "recovery", "block_device", "chr_file");
    show_av(&p, "recovery", "rootfs", "lnk_file");
    show_av(&p, "recovery", "sysfs", "dir");
    show_av(&p, "recovery", "sysfs", "file");
    show_av(&p, "recovery", "sysfs", "lnk_file");
    show_av(&p, "recovery", "device", "chr_file");
    show_av(&p, "recovery", "proc", "file");
    show_av(&p, "recovery", "recovery", "process");

    policydb_destroy(&p);
    return 0;
}
