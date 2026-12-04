"""Independent solvers: each one sees only what the browser receives and works out the answer."""
import ast
import hashlib
import ipaddress
import re
import string

A = string.ascii_uppercase


def of(p, kind):
    return [b for b in p["blocks"] if b["type"] == kind]


def tables(p):
    return of(p, "table")


def codes(p):
    return [b["text"] for b in of(p, "code")]


def note(p):
    return " ".join(b["text"] for b in of(p, "note"))


def items(p):
    return of(p, "choices")[0]["items"]


def one(found):
    found = list(found)
    assert len(found) == 1, f"expected exactly one solution, got {found}"
    return found[0]


def cipher(p):
    return of(p, "cipher")[0]["text"]


def minutes(value):
    h, m = value.split(":")
    return int(h) * 60 + int(m)


def caesar(p):
    n = int(re.search(r"moved (\d+)", note(p))[1])
    return "".join(A[(A.index(c) - n) % 26] if c in A else c for c in cipher(p))


def mirror(p):
    return cipher(p).translate(str.maketrans(A, A[::-1]))


def rails(p):
    c = cipher(p)
    top, bottom = c[:(len(c) + 1) // 2], c[(len(c) + 1) // 2:]
    return "".join(a + b for a, b in zip(top, bottom + " ")).strip()


def positions(p):
    off = int(re.search(r"with (\d+) added", note(p))[1])
    return " ".join("".join(A[int(n) - off - 1] for n in w.split("-")) for w in cipher(p).split("/") if w.strip()
                    for w in [w.strip()])


def weakest(p):
    words = "password dragon sunshine monkey football welcome museum archive".split()
    pattern = "(" + "|".join(w.replace("a", "[a@]").replace("o", "[o0]") for w in words) + ")(123|2026|2045|2046)[!?]"

    def weak(item):
        return re.fullmatch(pattern, item["lines"][0], re.IGNORECASE)
    return one(i["value"] for i in items(p) if weak(i))


def keyspace(p):
    v = dict(tables(p)[0]["rows"])
    size = {"digits (0-9)": 10, "lowercase letters (a-z)": 26, "hexadecimal symbols": 16}[v["Allowed symbols"]]
    return str(size ** int(v["Code length"]) // int(v["Guesses per second"]))


def reused(p):
    leaked = re.search(r"“(\w+)”", p["brief"])[1]
    rows = dict(tables(p)[0]["rows"])
    return one(u for u, h in rows.items() if h == rows[leaked] and u != leaked)


def predictable(p):
    v = dict(tables(p)[0]["rows"])
    return v["Pet"].capitalize() + v["Adopted"] + v["Badge symbol"]


def phishing(p):
    return one(i["value"] for i in items(p) if not i["lines"][2].startswith("Link: https://museum-archive.example/"))


def phone_call(p):
    bad = ("six digits", "current password", "did not start", "personal link")
    return one(n for n, line in tables(p)[0]["rows"] if any(b in line for b in bad))


def tactic(p):
    words = {"Tailgating": ("secure door", "staff gate"), "Baiting": ("memory stick", "download hides"),
             "Pretexting": ("invents an audit", "new contractor"), "Quid pro quo": ("tech support", "gift card"),
             "Shoulder surfing": ("watches the guard", "films an analyst"), "Phishing": ("mass email", "mailing list")}
    return one(i["value"] for i in items(p) if any(w in note(p) for w in words[i["value"]]))


def intruder_log(p):
    rows = tables(p)[0]["rows"]
    def guilty(ip):
        mine = [(a, r) for _, s, a, r, _ in rows if s == ip]
        return any(a.startswith("DELETE") for a, _ in mine) and any(r == "FAILED" for _, r in mine)
    return one({r[1] for r in rows if guilty(r[1])})


def firewall(p):
    source, port = re.search(r"source ([\d.]+), destination port (\d+)", note(p)).groups()
    for n, _, net, rule_port in tables(p)[0]["rows"]:
        if ipaddress.ip_address(source) in ipaddress.ip_network(net, strict=False) and rule_port in ("any", port):
            return n


def rogue_subnet(p):
    net = ipaddress.ip_network(re.search(r"subnet ([\d./]+\d)", p["brief"])[1])
    return one(ip for _, ip in tables(p)[0]["rows"] if ipaddress.ip_address(ip) not in net)


def acrostic(p):
    return "".join(line[0] for line in codes(p)[0].splitlines())


def pixels(p):
    bits = "".join(str(int(v) & 1) for row in tables(p)[0]["rows"] for v in row[1:])
    return "".join(chr(int(bits[i:i + 8], 2)) for i in range(0, 24, 8))


def whitespace(p):
    return "".join(chr(int(line.split("|")[1].replace("·", "0").replace("→", "1"), 2)) for line in codes(p)[0].splitlines())


def every_nth(p):
    memo, signed = [b["text"] for b in of(p, "note")]
    n = int(signed.split()[-1])
    return " ".join(memo.rstrip(".").split()[n - 1::n])


def photo_trail(p):
    camera = re.search(r"My (.+?) captured", note(p))[1]
    photos, sites = tables(p)
    shot = one(r for r in photos["rows"] if r[1] == camera)
    return min(sites["rows"], key=lambda s: (float(s[1]) - float(shot[2])) ** 2 + (float(s[2]) - float(shot[3])) ** 2)[0]


def reset_answer(p):
    posts = tables(p)[0]["rows"]
    pet = one(m[1] for _, t in posts if (m := re.search(r"Still miss (\w+),", t)))
    born = one(int(d[:4]) - int(m[1]) for d, t in posts if (m := re.match(r"(\d+) candles", t)))
    return f"{pet}{born}"


def registrant(p):
    rows = tables(p)[0]["rows"]
    known = one(r for r in rows if r[3] == "known malicious")
    return one(r[0] for r in rows if r != known and r[1:3] == known[1:3])


def attack_request(p):
    return one(i for i, path in tables(p)[0]["rows"] if re.search(r"' OR |UNION SELECT |'--|; DROP ", path))


def row_count(p):
    name, level = re.search(r"user_input:\s+(\w+)' OR clearance > (\d)", note(p)).groups()
    return str(sum(1 for n, c, _ in tables(p)[0]["rows"] if n == name or int(c) > int(level)))


def union_columns(p):
    n = codes(p)[0].splitlines()[0].count(",") + 1
    return one(i["value"] for i in items(p) if i["lines"][0].count("NULL") == n)


def authentic_file(p):
    header, print_, breach = re.search(r"header (\w+) · fingerprint ([\w-]+) · .* the (\d\d:\d\d) breach", note(p)).groups()
    return one(f for f, h, t, fp in tables(p)[0]["rows"] if h == header and fp == print_ and minutes(t) < minutes(breach))


def disguised(p):
    files, reference = tables(p)
    magic = {k.lower(): v for k, v in reference["rows"]}
    return one(f for f, head, _ in files["rows"] if not head.startswith(magic[f.rsplit(".", 1)[1]]))


def carved(p):
    chain = re.search(r"cluster chain (\w+)", p["brief"])[1]
    rows = sorted((int(o, 16), d) for o, c, d in tables(p)[0]["rows"] if c == chain)
    return bytes.fromhex("".join(d for _, d in rows)).decode()


def timezones(p):
    return min(tables(p)[0]["rows"], key=lambda r: (minutes(r[2]) - int(r[1][3:]) * 60) % 1440)[0]


def xor_word(p):
    high, low = map(int, re.search(r"\((\d+) << 4\) \| (\d+)", codes(p)[0]).groups())
    return "".join(chr(int(b, 16) ^ (high * 16 + low)) for b in cipher(p).split())


def trace(p):
    src = codes(p)[0]
    data = ast.literal_eval(re.search(r"data = (\[.*?\])", src)[1])
    total = int(re.search(r"total = (\d+)", src)[1])
    limit = int(re.search(r"v > (\d+)", src)[1])
    for i, v in enumerate(data):
        total += -i if v > limit else v * 2 if v % 2 == 0 else v
    return str(total)


def permissions(p):
    src = codes(p)[0]
    base, grant, deny, flip = (int(re.search(rf"{k}\s+= (\w+)", src)[1], 0) for k in ("base", "grant", "deny", "flip"))
    return str(((base | grant) & (~deny & 255)) ^ (flip & 15))


def stack_machine(p):
    stack = []
    for line in codes(p)[0].splitlines():
        op, *arg = line.split()
        if op == "PUSH":
            stack.append(int(arg[0]))
        elif op == "PRINT":
            return str(stack[-1])
        else:
            y, x = stack.pop(), stack.pop()
            stack.append({"MUL": lambda: x * y, "MOD": lambda: x % y, "SUB": lambda: x - y}[op]())


def process_tree(p):
    home = {"services.exe": r"C:\Windows\System32", "svchost.exe": r"C:\Windows\System32", "lsass.exe": r"C:\Windows\System32",
            "explorer.exe": r"C:\Windows", "WINWORD.EXE": r"C:\Program Files\Office", "backup.exe": r"C:\Program Files\ArchiveTools"}
    return one(r[0] for r in tables(p)[0]["rows"] if home.get(r[1]) != r[2])


def hidden_server(p):
    src = codes(p)[0]
    blob = ast.literal_eval(re.search(r"blob = (\[.*?\])", src)[1])
    off = int(re.search(r"n - (\d+)", src)[1])
    return "".join(chr(n - off) for n in reversed(blob))


def behaviour(p):
    clues = {"Ransomware": "payment note", "Keylogger": "keyboard hook", "Worm": "Spreads with no user",
             "Cryptominer": "mining pool", "Remote access trojan": "operator commands", "Wiper": "boot records"}
    return one(i["value"] for i in items(p) if clues[i["value"]] in codes(p)[0])


def indicators(p):
    digest, ip, mutex = re.search(r"hash (\w+) · connects to ([\d.]+) · creates mutex (\S+)", note(p)).groups()
    return one(r[0] for r in tables(p)[0]["rows"] if r[1:] == [digest, ip, mutex])


SOLVERS = {name: fn for name, fn in globals().items() if callable(fn) and name not in
           ("of", "tables", "codes", "note", "items", "one", "cipher", "minutes")}
