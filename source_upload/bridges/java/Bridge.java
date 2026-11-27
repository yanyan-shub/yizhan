import java.io.BufferedReader;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public class Bridge {
    static final String PROTO = "yizhan/1";

    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        PrintStream out = new PrintStream(new FileOutputStream(FileDescriptor.out), true, "UTF-8");
        String line;
        while ((line = in.readLine()) != null) {
            if (line.trim().isEmpty()) {
                continue;
            }
            Object rid = null;
            Map<String, Object> resp = new LinkedHashMap<String, Object>();
            try {
                Object parsed = Json.parse(line.trim());
                if (!(parsed instanceof Map)) {
                    throw new IllegalArgumentException("请求必须是 JSON 对象");
                }
                Map<String, Object> req = castMap(parsed);
                rid = req.get("id");
                Object proto = req.get("proto");
                if (proto != null && !PROTO.equals(proto)) {
                    throw new IllegalArgumentException("协议版本不符: " + proto);
                }
                resp.put("proto", PROTO);
                resp.put("id", rid);
                resp.put("ok", Boolean.TRUE);
                resp.put("result", handle(req));
            } catch (Throwable exc) {
                Map<String, Object> err = new LinkedHashMap<String, Object>();
                err.put("kind", exc.getClass().getSimpleName());
                err.put("message", exc.getMessage() == null ? "" : exc.getMessage());
                resp.clear();
                resp.put("proto", PROTO);
                resp.put("id", rid);
                resp.put("ok", Boolean.FALSE);
                resp.put("error", err);
            }
            out.println(Json.write(resp));
            out.flush();
        }
    }

    static Object handle(Map<String, Object> req) throws Exception {
        String op = str(req.get("op"));
        if ("hello".equals(op)) {
            return map(
                "hello", "world",
                "lang", "java",
                "version", System.getProperty("java.version"),
                "vm", System.getProperty("java.vm.name"),
                "encoding", System.getProperty("file.encoding")
            );
        }
        if ("bye".equals(op)) {
            return map("bye", Boolean.TRUE);
        }
        if ("call".equals(op)) {
            String method = str(req.get("method"));
            Map<String, Object> params = req.get("params") instanceof Map ? castMap(req.get("params")) : new LinkedHashMap<String, Object>();
            if ("echo".equals(method)) {
                return params;
            }
            if ("add".equals(method)) {
                double sum = num(params.get("a")) + num(params.get("b"));
                Object value = sum == Math.rint(sum) ? (Object) Long.valueOf((long) sum) : (Object) Double.valueOf(sum);
                return map("sum", value);
            }
            if ("sleep".equals(method)) {
                double seconds = num(params.get("seconds"));
                Thread.sleep((long) (seconds * 1000));
                return map("slept", params.get("seconds"));
            }
            if ("fail".equals(method)) {
                throw new IllegalStateException("bridge 故意失败：用来验证错误通道");
            }
            if ("crash".equals(method)) {
                System.out.flush();
                System.exit(3);
            }
            throw new IllegalArgumentException("未知方法: " + method);
        }
        throw new IllegalArgumentException("未知 op: " + op);
    }

    @SuppressWarnings("unchecked")
    static Map<String, Object> castMap(Object value) {
        return (Map<String, Object>) value;
    }

    static Map<String, Object> map(Object... kv) {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        for (int k = 0; k + 1 < kv.length; k += 2) {
            m.put(String.valueOf(kv[k]), kv[k + 1]);
        }
        return m;
    }

    static String str(Object value) {
        return value == null ? "" : String.valueOf(value);
    }

    static double num(Object value) {
        if (value instanceof Number) {
            return ((Number) value).doubleValue();
        }
        if (value == null) {
            return 0.0;
        }
        return Double.parseDouble(String.valueOf(value));
    }
}

final class Json {
    private final String text;
    private int pos;

    private Json(String text) {
        this.text = text;
    }

    static Object parse(String text) {
        Json parser = new Json(text);
        Object value = parser.value();
        parser.skip();
        if (parser.pos != text.length()) {
            throw new IllegalArgumentException("JSON 多余内容 at " + parser.pos);
        }
        return value;
    }

    static String write(Object value) {
        StringBuilder sb = new StringBuilder();
        writeValue(value, sb);
        return sb.toString();
    }

    private static void writeValue(Object value, StringBuilder sb) {
        if (value == null) {
            sb.append("null");
        } else if (value instanceof String) {
            writeString((String) value, sb);
        } else if (value instanceof Boolean) {
            sb.append(value.toString());
        } else if (value instanceof Double || value instanceof Float) {
            double d = ((Number) value).doubleValue();
            if (!Double.isInfinite(d) && !Double.isNaN(d) && d == Math.rint(d)) {
                sb.append((long) d);
            } else {
                sb.append(d);
            }
        } else if (value instanceof Number) {
            sb.append(value.toString());
        } else if (value instanceof Map) {
            sb.append('{');
            boolean first = true;
            for (Object entryObj : ((Map<?, ?>) value).entrySet()) {
                Map.Entry<?, ?> entry = (Map.Entry<?, ?>) entryObj;
                if (!first) {
                    sb.append(',');
                }
                first = false;
                writeString(String.valueOf(entry.getKey()), sb);
                sb.append(':');
                writeValue(entry.getValue(), sb);
            }
            sb.append('}');
        } else if (value instanceof Iterable) {
            sb.append('[');
            boolean first = true;
            for (Object item : (Iterable<?>) value) {
                if (!first) {
                    sb.append(',');
                }
                first = false;
                writeValue(item, sb);
            }
            sb.append(']');
        } else if (value instanceof Object[]) {
            sb.append('[');
            Object[] arr = (Object[]) value;
            for (int k = 0; k < arr.length; k++) {
                if (k > 0) {
                    sb.append(',');
                }
                writeValue(arr[k], sb);
            }
            sb.append(']');
        } else {
            writeString(String.valueOf(value), sb);
        }
    }

    private static void writeString(String s, StringBuilder sb) {
        sb.append('"');
        for (int k = 0; k < s.length(); k++) {
            char c = s.charAt(k);
            switch (c) {
                case '"':
                    sb.append("\\\"");
                    break;
                case '\\':
                    sb.append("\\\\");
                    break;
                case '\n':
                    sb.append("\\n");
                    break;
                case '\r':
                    sb.append("\\r");
                    break;
                case '\t':
                    sb.append("\\t");
                    break;
                default:
                    if (c < 0x20) {
                        sb.append(String.format("\\u%04x", (int) c));
                    } else {
                        sb.append(c);
                    }
            }
        }
        sb.append('"');
    }

    private void skip() {
        while (pos < text.length() && Character.isWhitespace(text.charAt(pos))) {
            pos++;
        }
    }

    private Object value() {
        skip();
        if (pos >= text.length()) {
            throw new IllegalArgumentException("JSON 提前结束");
        }
        char c = text.charAt(pos);
        if (c == '{') {
            return object();
        }
        if (c == '[') {
            return array();
        }
        if (c == '"') {
            return string();
        }
        if (c == 't') {
            expect("true");
            return Boolean.TRUE;
        }
        if (c == 'f') {
            expect("false");
            return Boolean.FALSE;
        }
        if (c == 'n') {
            expect("null");
            return null;
        }
        return number();
    }

    private void expect(String word) {
        if (!text.startsWith(word, pos)) {
            throw new IllegalArgumentException("JSON 不认识的值 at " + pos);
        }
        pos += word.length();
    }

    private Map<String, Object> object() {
        Map<String, Object> m = new LinkedHashMap<String, Object>();
        pos++;
        skip();
        if (pos < text.length() && text.charAt(pos) == '}') {
            pos++;
            return m;
        }
        while (true) {
            skip();
            String key = string();
            skip();
            if (pos >= text.length() || text.charAt(pos) != ':') {
                throw new IllegalArgumentException("JSON 对象缺冒号 at " + pos);
            }
            pos++;
            m.put(key, value());
            skip();
            if (pos >= text.length()) {
                throw new IllegalArgumentException("JSON 对象没闭合");
            }
            char c = text.charAt(pos);
            if (c == ',') {
                pos++;
                continue;
            }
            if (c == '}') {
                pos++;
                return m;
            }
            throw new IllegalArgumentException("JSON 对象没闭合 at " + pos);
        }
    }

    private List<Object> array() {
        List<Object> list = new java.util.ArrayList<Object>();
        pos++;
        skip();
        if (pos < text.length() && text.charAt(pos) == ']') {
            pos++;
            return list;
        }
        while (true) {
            list.add(value());
            skip();
            if (pos >= text.length()) {
                throw new IllegalArgumentException("JSON 数组没闭合");
            }
            char c = text.charAt(pos);
            if (c == ',') {
                pos++;
                continue;
            }
            if (c == ']') {
                pos++;
                return list;
            }
            throw new IllegalArgumentException("JSON 数组没闭合 at " + pos);
        }
    }

    private String string() {
        skip();
        if (pos >= text.length() || text.charAt(pos) != '"') {
            throw new IllegalArgumentException("JSON 需要字符串 at " + pos);
        }
        pos++;
        StringBuilder sb = new StringBuilder();
        while (pos < text.length()) {
            char c = text.charAt(pos++);
            if (c == '"') {
                return sb.toString();
            }
            if (c == '\\') {
                char esc = text.charAt(pos++);
                switch (esc) {
                    case 'n':
                        sb.append('\n');
                        break;
                    case 't':
                        sb.append('\t');
                        break;
                    case 'r':
                        sb.append('\r');
                        break;
                    case 'b':
                        sb.append('\b');
                        break;
                    case 'f':
                        sb.append('\f');
                        break;
                    case 'u':
                        sb.append((char) Integer.parseInt(text.substring(pos, pos + 4), 16));
                        pos += 4;
                        break;
                    default:
                        sb.append(esc);
                }
            } else {
                sb.append(c);
            }
        }
        throw new IllegalArgumentException("JSON 字符串没闭合");
    }

    private Object number() {
        int start = pos;
        while (pos < text.length()) {
            char c = text.charAt(pos);
            if (c == '-' || c == '+' || c == '.' || c == 'e' || c == 'E' || (c >= '0' && c <= '9')) {
                pos++;
            } else {
                break;
            }
        }
        String token = text.substring(start, pos);
        if (token.isEmpty()) {
            throw new IllegalArgumentException("JSON 需要数字 at " + start);
        }
        if (token.indexOf('.') >= 0 || token.indexOf('e') >= 0 || token.indexOf('E') >= 0) {
            return Double.valueOf(token);
        }
        try {
            return Long.valueOf(token);
        } catch (NumberFormatException exc) {
            return Double.valueOf(token);
        }
    }
}
