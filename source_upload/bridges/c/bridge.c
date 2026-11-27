#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#else
#include <unistd.h>
#endif

#define PROTO "yizhan/1"
#define MAX_LINE 1048576

static char *find_key(char *s, const char *key) {
    char pat[64];
    char *p;
    snprintf(pat, sizeof(pat), "\"%s\"", key);
    p = strstr(s, pat);
    if (!p) {
        return NULL;
    }
    p += strlen(pat);
    while (*p == ' ' || *p == '\t') {
        p++;
    }
    if (*p != ':') {
        return NULL;
    }
    p++;
    while (*p == ' ' || *p == '\t') {
        p++;
    }
    return p;
}

static void read_id(char *line, char *out, size_t cap) {
    char *p = find_key(line, "id");
    size_t n = 0;
    if (!p) {
        snprintf(out, cap, "null");
        return;
    }
    if (*p == '"') {
        out[n++] = '"';
        p++;
        while (*p && *p != '"' && n + 3 < cap) {
            if (*p == '\\' && p[1]) {
                out[n++] = *p++;
                out[n++] = *p++;
            } else {
                out[n++] = *p++;
            }
        }
        if (*p == '"') {
            out[n++] = '"';
        }
    } else {
        while (*p && *p != ',' && *p != '}' && *p != ' ' && *p != '\t' && *p != '\n' && n + 1 < cap) {
            out[n++] = *p++;
        }
    }
    out[n] = 0;
}

static int read_str(char *p, char *out, size_t cap) {
    size_t n = 0;
    if (!p || *p != '"') {
        return 0;
    }
    p++;
    while (*p && *p != '"') {
        if (*p == '\\' && p[1]) {
            p++;
            if (*p == 'n') {
                out[n++] = '\n';
            } else if (*p == 't') {
                out[n++] = '\t';
            } else if (*p == 'r') {
                out[n++] = '\r';
            } else if (*p == 'u') {
                out[n++] = '?';
                if (p[1] && p[2] && p[3] && p[4]) {
                    p += 4;
                }
            } else {
                out[n++] = *p;
            }
            p++;
        } else {
            out[n++] = *p++;
        }
        if (n + 2 >= cap) {
            break;
        }
    }
    out[n] = 0;
    return 1;
}

static char *copy_params(char *line) {
    char *p = find_key(line, "params");
    char *start;
    char *cur;
    int depth = 0;
    int in_str = 0;
    size_t n;
    char *buf;
    if (!p || *p != '{') {
        return NULL;
    }
    start = p;
    cur = p;
    while (*cur) {
        if (in_str) {
            if (*cur == '\\' && cur[1]) {
                cur += 2;
                continue;
            }
            if (*cur == '"') {
                in_str = 0;
            }
        } else {
            if (*cur == '"') {
                in_str = 1;
            } else if (*cur == '{') {
                depth++;
            } else if (*cur == '}') {
                depth--;
                if (depth == 0) {
                    cur++;
                    break;
                }
            }
        }
        cur++;
    }
    if (depth != 0) {
        return NULL;
    }
    n = (size_t)(cur - start);
    buf = (char *)malloc(n + 1);
    if (!buf) {
        return NULL;
    }
    memcpy(buf, start, n);
    buf[n] = 0;
    return buf;
}

static void send_error(const char *id, const char *message) {
    printf("{\"proto\":\"%s\",\"id\":%s,\"ok\":false,\"error\":{\"kind\":\"BridgeError\",\"message\":\"%s\"}}\n", PROTO, id, message);
    fflush(stdout);
}

int main(void) {
    static char line[MAX_LINE];
    while (fgets(line, sizeof(line), stdin)) {
        char id[256];
        char op[64] = "";
        char method[128] = "";
        char *p;
        size_t len = strlen(line);
        while (len > 0 && (line[len - 1] == '\n' || line[len - 1] == '\r')) {
            line[--len] = 0;
        }
        if (len == 0) {
            continue;
        }
        read_id(line, id, sizeof(id));
        p = find_key(line, "op");
        read_str(p, op, sizeof(op));
        p = find_key(line, "proto");
        if (p) {
            char proto[64];
            if (read_str(p, proto, sizeof(proto)) && proto[0] && strcmp(proto, PROTO) != 0) {
                send_error(id, "协议版本不符");
                continue;
            }
        }
        if (strcmp(op, "hello") == 0) {
            printf("{\"proto\":\"%s\",\"id\":%s,\"ok\":true,\"result\":{\"hello\":\"world\",\"lang\":\"c\",\"compiler\":\"%s\"}}\n", PROTO, id, __VERSION__);
        } else if (strcmp(op, "bye") == 0) {
            printf("{\"proto\":\"%s\",\"id\":%s,\"ok\":true,\"result\":{\"bye\":true}}\n", PROTO, id);
            fflush(stdout);
            return 0;
        } else if (strcmp(op, "call") == 0) {
            p = find_key(line, "method");
            read_str(p, method, sizeof(method));
            if (strcmp(method, "echo") == 0) {
                char *params = copy_params(line);
                printf("{\"proto\":\"%s\",\"id\":%s,\"ok\":true,\"result\":%s}\n", PROTO, id, params ? params : "{}");
                free(params);
            } else if (strcmp(method, "add") == 0) {
                char *params = copy_params(line);
                double a = 0;
                double b = 0;
                double sum;
                if (params) {
                    char *pa = find_key(params, "a");
                    char *pb = find_key(params, "b");
                    if (pa) {
                        a = strtod(pa, NULL);
                    }
                    if (pb) {
                        b = strtod(pb, NULL);
                    }
                    free(params);
                }
                sum = a + b;
                if (sum == (double)(long long)sum) {
                    printf("{\"proto\":\"%s\",\"id\":%s,\"ok\":true,\"result\":{\"sum\":%lld}}\n", PROTO, id, (long long)sum);
                } else {
                    printf("{\"proto\":\"%s\",\"id\":%s,\"ok\":true,\"result\":{\"sum\":%.6f}}\n", PROTO, id, sum);
                }
            } else if (strcmp(method, "sleep") == 0) {
                char *params = copy_params(line);
                double seconds = 0;
                if (params) {
                    char *ps = find_key(params, "seconds");
                    if (ps) {
                        seconds = strtod(ps, NULL);
                    }
                    free(params);
                }
#ifdef _WIN32
                Sleep((DWORD)(seconds * 1000));
#else
                usleep((useconds_t)(seconds * 1000000));
#endif
                printf("{\"proto\":\"%s\",\"id\":%s,\"ok\":true,\"result\":{\"slept\":%g}}\n", PROTO, id, seconds);
            } else if (strcmp(method, "fail") == 0) {
                send_error(id, "bridge 故意失败：用来验证错误通道");
            } else if (strcmp(method, "crash") == 0) {
                fflush(stdout);
                exit(3);
            } else {
                send_error(id, "未知方法");
            }
        } else {
            send_error(id, "未知 op");
        }
        fflush(stdout);
    }
    return 0;
}
