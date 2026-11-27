# 译站协议 yizhan/1

一句话：**stdin 一行一个 JSON 请求，stdout 一行一个 JSON 响应，UTF-8，LF 结尾。**

译站启动桥进程后，请求-响应严格配对；一次启动可以连续处理多行，直到收到 `op=bye`、stdin 关闭或进程退出。

---

## 1. 传输

| 项 | 约定 |
| --- | --- |
| 请求方向 | 译站 → 桥进程 stdin |
| 响应方向 | 桥进程 stdout → 译站 |
| 编码 | UTF-8（无 BOM），不允许按系统代码页写 |
| 分隔 | 一行一个 JSON，行尾 `\n`（Windows 允许 `\r\n`） |
| 大小 | 单行建议不超过 1 MB |
| stdout | **只允许协议行**；日志、警告、进度一律写 stderr |
| stderr | 译站会收集，进程崩溃或超时时作为诊断信息展示 |

---

## 2. 请求

```json
{"proto": "yizhan/1", "id": 0, "op": "hello"}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `proto` | string | 否 | 建议带；不等于 `yizhan/1` 时桥应返回协议错误 |
| `id` | 任意 JSON 值 | 是 | 请求编号；响应必须原样回传 |
| `op` | string | 是 | `hello` / `call` / `bye` |

`op=call` 时额外两个字段：

```json
{"proto":"yizhan/1","id":1,"op":"call","method":"add","params":{"a":19,"b":23}}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `method` | string | 是 | 桥内方法名 |
| `params` | object | 否 | 参数对象；没有就是 `{}` |

---

## 3. 响应

成功：

```json
{"proto":"yizhan/1","id":0,"ok":true,"result":{"hello":"world"}}
```

失败：

```json
{"proto":"yizhan/1","id":1,"ok":false,"error":{"kind":"ValueError","message":"未知方法: foo"}}
```

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `proto` | string | 是 | 必须是 `yizhan/1` |
| `id` | 任意 | 是 | 与请求一致，否则译站报「响应 id 不匹配」 |
| `ok` | boolean | 是 | 成功/失败 |
| `result` | object | 成功时 | 结果对象；没有返回值就给 `{}` |
| `error.kind` | string | 失败时 | 错误类型名，如 `ValueError` |
| `error.message` | string | 失败时 | 人类可读的原因，建议中文 |

**注意**：`ok:false` 是桥内业务错误，译站会正常返回并显示 `[桥内错误]`，退出码 `1`。进程崩溃、超时、非 JSON 输出属于**传输层错误**，译站打印原始命令并以退出码 `5` 结束。两者不要混。

---

## 4. op 语义

### hello

```json
→ {"proto":"yizhan/1","id":0,"op":"hello"}
← {"proto":"yizhan/1","id":0,"ok":true,"result":{
     "hello":"world","lang":"python","version":"3.12.10",
     "exe":"C:\\...\\python.exe"
   }}
```

`result.hello` 必须是 `"world"`。`selftest` 靠它判断桥是否真的通了。其余字段自由发挥（版本、编译器、平台等）。

### call

调用桥里的一个方法。

```json
→ {"proto":"yizhan/1","id":1,"op":"call","method":"echo","params":{"text":"你好，世界"}}
← {"proto":"yizhan/1","id":1,"ok":true,"result":{"text":"你好，世界"}}
```

### bye

```json
→ {"proto":"yizhan/1","id":2,"op":"bye"}
← {"proto":"yizhan/1","id":2,"ok":true,"result":{"bye":true}}
```

桥应回复后退出。译站收到响应后会关闭 stdin，再等 2 秒，超时则杀进程树。

---

## 5. 编码

- 所有 JSON 按 UTF-8 编码，允许直接出现中文，不强制 `\uXXXX`。
- 桥内部如果从 stdin 读文本，必须按 UTF-8 解码；不要用系统默认代码页（Windows 上是 GBK）。
- 桥往 stdout 写之前不要做代码页转换。
- PowerShell 5.1 的脚本文件必须是 **UTF-8 with BOM**，否则脚本里的中文会按 GBK 读成乱码。译站生成桥时已经处理。

---

## 6. 超时、崩溃与生命周期

1. 译站启动进程后先发 `hello`（或第一个请求），等待响应的默认上限是 20 秒，可以用 `--timeout` 改。
2. 超时：译站杀整个进程树（Windows 用 `taskkill /T /F`），报「桥在 N 秒内没有响应」，退出码 `5`。
3. 崩溃：stdout 读到 EOF 时译站读取退出码，报「桥进程没有返回就走了（退出码 N）」。
4. 非 JSON 行：译站最多跳过 6 行；超过就报协议错误，并把最后一行原文带出来。
5. `proto` 不符、`id` 不匹配、响应不是对象：都按协议错误处理，提示重新生成桥模板。

桥在收到 `bye` 或 stdin EOF 后应该正常退出（退出码 0）。如果桥自己注册了清理逻辑，放在退出前做。

---

## 7. 版本演进

- `proto` 字段是唯一的版本开关。新增可选字段不算破坏；删除字段、改语义必须升到 `yizhan/2`。
- 译站遇到不认识的 `proto` 会拒绝连接，并提示桥模板版本不一致。
- 桥应当忽略不认识的额外字段，保证向前兼容。

---

## 8. 最小桥实现（C 伪代码）

```c
while (fgets(line, sizeof line, stdin)) {
    id   = extract_id(line);
    op   = extract_string(line, "op");
    if (strcmp(op, "hello") == 0) {
        printf("{\"proto\":\"yizhan/1\",\"id\":%s,\"ok\":true,"
               "\"result\":{\"hello\":\"world\",\"lang\":\"c\"}}\n", id);
    } else if (strcmp(op, "bye") == 0) {
        printf("{\"proto\":\"yizhan/1\",\"id\":%s,\"ok\":true,"
               "\"result\":{\"bye\":true}}\n", id);
        return 0;
    } else {
        printf("{\"proto\":\"yizhan/1\",\"id\":%s,\"ok\":false,"
               "\"error\":{\"kind\":\"ValueError\",\"message\":\"未知 op\"}}\n", id);
    }
    fflush(stdout);
}
```

完整可运行的版本在 `bridges/c/bridge.c`，另外四个语言的模板在 `bridges/` 下。

---

## 9. 已知限制

- 没有请求并发：一次一问一答，`id` 是为将来多路复用留的。
- 没有认证：桥是本机进程，权限就是你自己的权限。
- 大对象（几十 MB 的 JSON）没有做流式处理，建议把大数据放文件、协议里传路径。
- 超时杀进程树依赖 `taskkill`；如果是 WSL 里的进程，杀的是 `wsl.exe`，Linux 侧可能残留，重新 `bridge c --build` 即可恢复。
