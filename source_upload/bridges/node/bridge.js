const readline = require("readline");

const PROTO = "yizhan/1";

function handle(req) {
  const op = req.op;
  if (op === "hello") {
    return {
      hello: "world",
      lang: "node",
      version: process.versions.node,
      v8: process.versions.v8,
      platform: process.platform,
    };
  }
  if (op === "bye") return { bye: true };
  if (op === "call") {
    const method = req.method;
    const params = req.params || {};
    if (method === "echo") return params;
    if (method === "add") return { sum: Number(params.a || 0) + Number(params.b || 0) };
    if (method === "sleep") {
      return new Promise((resolve) => setTimeout(() => resolve({ slept: params.seconds }), Number(params.seconds || 1) * 1000));
    }
    if (method === "fail") throw new Error("bridge 故意失败：用来验证错误通道");
    if (method === "crash") {
      process.exit(3);
    }
    throw new Error("未知方法: " + method);
  }
  throw new Error("未知 op: " + op);
}

function emit(obj) {
  process.stdout.write(JSON.stringify(obj) + "\n");
}

async function processLine(line) {
  line = line.trim();
  if (!line) return;
  let id = null;
  try {
    const req = JSON.parse(line);
    id = req.id;
    if (req.proto && req.proto !== PROTO) throw new Error("协议版本不符: " + req.proto);
    const result = await handle(req);
    emit({ proto: PROTO, id, ok: true, result });
  } catch (err) {
    emit({ proto: PROTO, id, ok: false, error: { kind: (err && err.name) || "Error", message: (err && err.message) || String(err) } });
  }
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
let chain = Promise.resolve();
rl.on("line", (line) => {
  chain = chain.then(() => processLine(line));
});
rl.on("close", () => {
  chain.then(() => process.exit(0));
});
