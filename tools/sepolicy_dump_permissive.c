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

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "usage: %s policy\n", argv[0]);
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
        return 1;
    }
    fclose(in);

    type_datum_t *rt = (type_datum_t *)lookup(&p.p_types, "recovery");
    printf("recovery value=%u\n", rt ? rt->s.value : 0);
    printf("permissive bits:\n");

    ebitmap_node_t *node;
    unsigned int i;
    ebitmap_for_each_positive_bit(&p.permissive_map, node, i) {
        printf("  bit=%u", i);
        hashtab_t types = p.p_types.table;
        unsigned int b;
        for (b = 0; b < types->size; b++) {
            hashtab_ptr_t n;
            for (n = types->htable[b]; n; n = n->next) {
                type_datum_t *td = (type_datum_t *)n->datum;
                if (td && td->s.value == i) {
                    printf(" type=%s", (const char *)n->key);
                }
            }
        }
        printf("\n");
    }
    policydb_destroy(&p);
    return 0;
}
