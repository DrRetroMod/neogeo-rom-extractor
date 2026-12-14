// Start the bundled interpreter even when a file manager launches us elsewhere.
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(void) {
    char path[PATH_MAX];
    ssize_t len = readlink("/proc/self/exe", path, sizeof(path));
    if (len <= 0 || len >= (ssize_t)sizeof(path)) return 1;
    path[len] = 0;
    char *file = strrchr(path, '/');
    if (!file) return 1;
    *file = 0;
    if (chdir(path) == -1) return 1;
    const char *python = "./runtime/bin/python3.13";
    execl(python, python, "-E", "-s", "-B", "-X", "utf8", "ng_ui.py", (char *)NULL);
    perror("Could not start the bundled Python runtime");
    return 1;
}
