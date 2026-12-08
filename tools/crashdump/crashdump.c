#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <ucontext.h>

static int out_fd = 2;

static void emit(const char *s) { write(out_fd, s, strlen(s)); }

static void dump_maps(void) {
    char buf[4096], line[512];
    int fd = open("/proc/self/maps", O_RDONLY), n, li = 0;
    if (fd < 0) return;
    while ((n = read(fd, buf, sizeof buf)) > 0) {
        for (int i = 0; i < n; i++) {
            if (li < (int)sizeof line - 2) line[li++] = buf[i];
            if (buf[i] == '\n') {
                line[li] = 0;
                if (strstr(line, "xp ")) { emit("crashdump map "); emit(line); }
                li = 0;
            }
        }
    }
    close(fd);
}

static void handler(int sig, siginfo_t *si, void *uc_) {
    ucontext_t *uc = uc_;
    char b[256];
    out_fd = open("/tmp/crashdump.txt", O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (out_fd < 0) out_fd = 2;
    else fchmod(out_fd, 0644);
    snprintf(b, sizeof b, "crashdump sig=%d pid=%d tid=%d addr=%p pc=%llx lr=%llx sp=%llx\n", sig, getpid(),
             gettid(), si->si_addr, uc->uc_mcontext.pc, uc->uc_mcontext.regs[30], uc->uc_mcontext.sp);
    emit(b);
    for (int i = 0; i < 30; i += 3) {
        snprintf(b, sizeof b, "crashdump x%d=%llx x%d=%llx x%d=%llx\n", i, uc->uc_mcontext.regs[i], i + 1,
                 uc->uc_mcontext.regs[i + 1], i + 2, uc->uc_mcontext.regs[i + 2]);
        emit(b);
    }
    unsigned long long *fp = (unsigned long long *)uc->uc_mcontext.regs[29];
    for (int i = 0; i < 24 && fp && ((unsigned long long)fp & 7) == 0; i++) {
        snprintf(b, sizeof b, "crashdump frame%d ret=%llx\n", i, fp[1]);
        emit(b);
        unsigned long long *next = (unsigned long long *)fp[0];
        if (next <= fp) break;
        fp = next;
    }
    dump_maps();
    signal(sig, SIG_DFL);
    raise(sig);
}

__attribute__((constructor)) static void init(void) {
    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = handler;
    sa.sa_flags = SA_SIGINFO | SA_ONSTACK;
    sigaction(SIGSEGV, &sa, 0);
    sigaction(SIGBUS, &sa, 0);
    sigaction(SIGABRT, &sa, 0);
}

struct cn7c_log_message {
    size_t struct_size;
    int buffer_id;
    int priority;
    const char *tag;
    const char *file;
    unsigned line;
    const char *message;
};

static void log_line(int prio, const char *tag, const char *msg) {
    static int fd = -1;
    char b[96];
    if (fd < 0) {
        fd = open("/tmp/ks_log.txt", O_WRONLY | O_CREAT | O_APPEND, 0644);
        if (fd >= 0) fchmod(fd, 0644);
    }
    if (fd < 0) return;
    static char comm[32];
    if (!comm[0]) {
        int c = open("/proc/self/comm", O_RDONLY);
        int n = c >= 0 ? read(c, comm, sizeof comm - 1) : 0;
        if (c >= 0) close(c);
        if (n > 0 && comm[n - 1] == 10) n--;
        comm[n > 0 ? n : 0] = 0;
    }
    snprintf(b, sizeof b, "%d %s %d %s: ", getpid(), comm, prio, tag ? tag : "-");
    write(fd, b, strlen(b));
    if (msg) write(fd, msg, strlen(msg));
    write(fd, "\n", 1);
}

void __android_log_write_log_message(struct cn7c_log_message *m) { log_line(m->priority, m->tag, m->message); }
int __android_log_buf_write(int buf, int prio, const char *tag, const char *msg) { (void)buf; log_line(prio, tag, msg); return 1; }
int __android_log_write(int prio, const char *tag, const char *msg) { log_line(prio, tag, msg); return 1; }
int __android_log_is_loggable(int prio, const char *tag, int def) { (void)prio; (void)tag; (void)def; return 1; }
int __android_log_is_loggable_len(int prio, const char *tag, size_t len, int def) { (void)prio; (void)tag; (void)len; (void)def; return 1; }
int __android_log_vprint(int prio, const char *tag, const char *fmt, va_list ap) {
    char m[1024];
    vsnprintf(m, sizeof m, fmt, ap);
    log_line(prio, tag, m);
    return 1;
}
int __android_log_print(int prio, const char *tag, const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    __android_log_vprint(prio, tag, fmt, ap);
    va_end(ap);
    return 1;
}
int __android_log_buf_print(int buf, int prio, const char *tag, const char *fmt, ...) {
    va_list ap;
    (void)buf;
    va_start(ap, fmt);
    __android_log_vprint(prio, tag, fmt, ap);
    va_end(ap);
    return 1;
}
