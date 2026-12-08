#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

/* liblog datagram: id(1) tid(2) sec(4) nsec(4) | prio(1) tag\0 msg\0 */
int main(void) {
    const char *e = getenv("ANDROID_SOCKET_logdw");
    if (!e) return 1;
    int s = atoi(e);
    char buf[5 * 1024 + 64], line[6 * 1024];
    for (;;) {
        ssize_t n = recv(s, buf, sizeof buf - 1, 0);
        if (n <= 0) continue;
        buf[n] = 0;
        if (n < 13 || buf[0] == 2 || buf[0] == 4) continue;
        unsigned tid = (unsigned char)buf[1] | ((unsigned char)buf[2] << 8);
        int prio = buf[11];
        const char *tag = buf + 12;
        size_t tl = strnlen(tag, n - 12);
        const char *msg = tag + tl + 1;
        if (msg >= buf + n) msg = "";
        int l = snprintf(line, sizeof line, "%u %d %s: %s\n", tid, prio, tag, msg);
        int fd = open("/tmp/logd.txt", O_WRONLY | O_CREAT | O_APPEND, 0644);
        if (fd < 0) fd = open("/dev/cn7c_logd.txt", O_WRONLY | O_CREAT | O_APPEND, 0644);
        if (fd >= 0) {
            fchmod(fd, 0644);
            write(fd, line, l > (int)sizeof line ? (int)sizeof line : l);
            close(fd);
        }
    }
}
