"""Randomised question bank.

Every template is a generator: it receives a random source and builds a brand new puzzle.
Only the "payload" is ever sent to the browser. "answers" and "hint" stay on the server
until the answer is accepted or the hint is paid for.
"""
import hashlib
import ipaddress
import re
import string

TIERS = [
    ("Easy", "The Solar Revolution", ["cryptography", "passwords", "social"]),
    ("Medium", "The Open Network", ["network", "stego", "osint", "sqli"]),
    ("Hard", "The Next Frontier", ["forensics", "binary", "malware"]),
]
CATEGORIES = {
    "cryptography": ("Cryptography & Encryption", "The Forgotten Memory"),
    "passwords": ("Password Security", "The Weakest Lock"),
    "social": ("Social Engineering", "The Friendly Stranger"),
    "network": ("Network Security", "The Invisible Intruder"),
    "stego": ("Steganography", "Hidden in Plain Sight"),
    "osint": ("OSINT", "The Public Trail"),
    "sqli": ("SQL Injection", "The Talking Database"),
    "forensics": ("Digital Forensics", "The Lost Discovery"),
    "binary": ("Binary & Code Analysis", "The Machine Language"),
    "malware": ("Malware Analysis", "The Silent Infection"),
}
TOTAL_LEVELS = sum(len(t[2]) for t in TIERS)
BANK = {key: {} for key in CATEGORIES}


def template(category):
    def register(function):
        BANK[category][function.__name__] = function
        return function
    return register


# ---------- shared material ----------
ADJECTIVES = "SOLAR SILENT HIDDEN GOLDEN FROZEN ANCIENT BRIGHT SECRET LUNAR DIGITAL QUIET CRIMSON".split()
NOUNS = "ARCHIVE SIGNAL MEMORY BEACON LANTERN ORCHID FALCON HARBOR CIPHER GARDEN ENGINE COMET".split()
VERBS = "GUARDS OPENS HIDES WAKES CARRIES SHIELDS FOLLOWS SAVES".split()
OBJECTS = "THE KEY THE TRUTH THE FUTURE THE VAULT THE RECORD THE DOOR".replace("THE ", "THE_").split()
SHORT = "NOVA ECHO ATOM IRIS ORBIT PIXEL QUARK VAULT PRISM RADAR EMBER LOTUS ZENITH HELIX".split()
NAMES = "amira bilal chen dalia elias farah goran hana ines jonas karim lina mateo nour omar priya rami salma tariq yara".split()


def phrase(r):
    return f"{r.choice(ADJECTIVES)} {r.choice(NOUNS)} {r.choice(VERBS)} {r.choice(OBJECTS).replace('_', ' ')}"


def doc_ip(r):
    return f"{r.choice(['192.0.2', '198.51.100', '203.0.113'])}.{r.randint(2, 253)}"


def hexs(r, n):
    return "".join(r.choice("0123456789ABCDEF") for _ in range(n))


def clock(minutes):
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def text(kind, body):
    return {"type": kind, "text": body}


def note(body):
    return text("note", body)


def code(body):
    return text("code", body)


def table(head, rows, caption=""):
    return {"type": "table", "head": head, "rows": [[str(c) for c in row] for row in rows], "caption": caption}


def choices(items):
    return {"type": "choices", "items": [{"value": v, "title": t, "lines": lines} for v, t, lines in items]}


def puzzle(brief, blocks, label, answers, hint, norm="alnum", placeholder="Type your answer", key=None):
    answers = [str(a) for a in (answers if isinstance(answers, list) else [answers])]
    return {"brief": brief, "blocks": blocks, "label": label, "placeholder": placeholder,
            "answers": answers, "norm": norm, "hint": hint, "key": key or answers[0]}


def normalise(value, norm):
    value = value.strip()
    if norm == "exact":
        return value
    if norm == "lower":
        return value.casefold().rstrip(".")
    if norm == "number":
        compact = re.sub(r"[ ,_]", "", value)
        return str(int(compact)) if re.fullmatch(r"-?\d{1,15}", compact) else "?" + value
    if norm == "file":
        return re.sub(r"\.[a-z0-9]{2,4}$", "", value.casefold())
    return re.sub(r"[^a-z0-9]", "", value.casefold())


ASCII_REF = code("ASCII  A=65 B=66 C=67 D=68 E=69 F=70 G=71 H=72 I=73 J=74 K=75 L=76 M=77\n"
                 "       N=78 O=79 P=80 Q=81 R=82 S=83 T=84 U=85 V=86 W=87 X=88 Y=89 Z=90")
ALPHA = string.ascii_uppercase


def shift(message, n):
    return "".join(ALPHA[(ALPHA.index(c) + n) % 26] if c in ALPHA else c for c in message)


# ---------- cryptography ----------
@template("cryptography")
def caesar(r):
    plain, n = phrase(r), r.randint(3, 11)
    cipher = shift(plain, n)
    return puzzle("An encrypted message was recovered from the damaged archive. Decode it to reveal the access phrase.",
                  [text("cipher", cipher), code(ALPHA), note(f"Recovered note: every letter was moved {n} places forward in the alphabet.")],
                  "Decode the message", plain,
                  f"Work backwards: count {n} places toward A, wrapping from A to Z. The first cipher letter {cipher[0]} becomes {plain[0]}.")


@template("cryptography")
def mirror(r):
    plain = phrase(r)
    cipher = plain.translate(str.maketrans(ALPHA, ALPHA[::-1]))
    return puzzle("A curator protected this phrase with one of the oldest substitution ciphers. Recover it.",
                  [text("cipher", cipher), code(ALPHA), note("Recovered note: “I held the alphabet up to a mirror.”")],
                  "Decode the message", plain,
                  "This is the Atbash cipher. The first and last letters of the alphabet trade places, then the second and second-to-last, and so on.")


@template("cryptography")
def rails(r):
    plain = phrase(r).replace(" ", "")
    cipher = plain[0::2] + plain[1::2]
    return puzzle("The phrase was written in a zigzag across two rails, then each rail was copied out in turn. Rebuild it.",
                  [text("cipher", cipher), note(f"The message has {len(plain)} letters and no spaces. The top rail was copied first.")],
                  "Rebuild the phrase (spaces optional)", plain,
                  f"The first {(len(plain) + 1) // 2} letters are the top rail. Write them with gaps between, then drop the remaining letters into the gaps in order.")


@template("cryptography")
def positions(r):
    plain = f"{r.choice(ADJECTIVES)} {r.choice(NOUNS)}"
    cipher = "  /  ".join("-".join(str(ALPHA.index(c) + 1) for c in word) for word in plain.split())
    offset = r.randint(2, 6)
    cipher = re.sub(r"\d+", lambda m: str(int(m.group()) + offset), cipher)
    return puzzle("Numbers replaced the letters, and then someone tried to be extra careful.",
                  [text("cipher", cipher), note(f"Each number is a letter's position in the alphabet (A=1) with {offset} added to it.")],
                  "Decode the two words", plain,
                  f"Subtract {offset} from every number first. Only then convert each result into the letter at that position.")


# ---------- password security ----------
@template("passwords")
def weakest(r):
    word = r.choice("password dragon sunshine monkey football welcome museum archive".split())
    weak = word.capitalize().replace("a", "@").replace("o", "0") + str(r.choice([123, 2026, 2045, 2046])) + r.choice("!?")
    def random_password(n):
        return "".join(r.choice(string.ascii_letters + string.digits + "#%&*+=") for _ in range(n))
    strong = [random_password(14), "-".join(r.sample("velvet otter quantum maple glacier violin pebble cactus".split(), 4)), random_password(16)]
    options = [weak] + strong
    r.shuffle(options)
    ids = [chr(65 + i) for i in range(4)]
    return puzzle("An attacker is running a dictionary list with common substitutions against four vault passwords. Which one falls first?",
                  [choices([(i, f"Password {i}", [p]) for i, p in zip(ids, options)])], "Enter the letter", ids[options.index(weak)],
                  "Symbols alone do not make strength. Mentally swap look-alike characters back into letters and look for an ordinary word followed by a predictable ending.",
                  placeholder="A, B, C or D", key=weak)


@template("passwords")
def keyspace(r):
    kind, size = r.choice([("digits (0-9)", 10), ("lowercase letters (a-z)", 26), ("hexadecimal symbols", 16)])
    length = r.randint(4, 6)
    total = size ** length
    rate = r.choice([d for d in (4, 8, 10, 16, 20, 25, 50, 100, 200, 250, 400, 500, 1000) if total % d == 0])
    return puzzle("Estimate how long the vault lock can resist an exhaustive search.",
                  [table(["Setting", "Value"], [["Code length", length], ["Allowed symbols", kind], ["Guesses per second", rate]])],
                  "Worst case, how many seconds to try every code?", total // rate,
                  "First count the possible codes: the number of symbols multiplied by itself once for each position. Then divide by the guessing speed.",
                  norm="number", placeholder="A whole number of seconds", key=f"{size}-{length}-{rate}")


@template("passwords")
def reused(r):
    users = r.sample(NAMES, 6)
    secret = r.choice(SHORT).lower() + str(r.randint(100, 999))
    digest = hashlib.md5(secret.encode()).hexdigest()
    twin = r.choice(users[1:])
    rows = []
    for user in users:
        if user in (users[0], twin):
            value = digest
        else:
            i = r.randrange(8, 30)
            value = digest[:i] + r.choice([c for c in "0123456789abcdef" if c != digest[i]]) + digest[i + 1:]
        rows.append([user, value])
    r.shuffle(rows)
    return puzzle(f"The old password table has no salt. The password for “{users[0]}” has leaked. Which other account is now exposed?",
                  [table(["Account", "Unsalted MD5"], rows)], "Enter the account name", twin,
                  "Without a salt, identical passwords always produce identical hashes. Compare whole strings, because some differ by a single character.",
                  norm="lower", key=twin + digest)


@template("passwords")
def predictable(r):
    name, pet = r.choice(NAMES).capitalize(), r.choice(SHORT).capitalize()
    year, symbol = r.randint(1998, 2024), r.choice("!#$&*")
    decoy = r.choice([s for s in SHORT if s.capitalize() != pet]).capitalize()
    return puzzle(f"{name} follows a predictable recipe. Reconstruct the password to show why personal details make poor secrets.",
                  [note("Leaked habit: “My pet's name with a capital letter, then the year we adopted it, then the symbol on my badge.”"),
                   table(["Public detail", "Value"], [["Pet", pet.lower()], ["Adopted", year], ["Favourite robot", decoy],
                                                     ["Birth year", year - r.randint(8, 25)], ["Badge symbol", symbol]])],
                  "Type the password exactly", f"{pet}{year}{symbol}",
                  "Use only the three ingredients named in the habit, in that order, with no spaces. Capitalisation counts.",
                  norm="exact")


# ---------- social engineering ----------
@template("social")
def phishing(r):
    domain = "museum-archive.example"
    fake = r.choice(["museum-arch1ve.example", "museum-archive.support-desk.example", "rnuseum-archive.example", "museum-archlve.example"])
    people = r.sample(NAMES, 4)
    genuine = [
        ("Exhibit rota for next week", "The rota is on the intranet", "/rota"),
        ("Minutes from the curators' meeting", "Minutes are attached to the team page", "/minutes"),
        ("Cafeteria menu", "This week's menu is now online", "/menu"),
        ("Scheduled maintenance", "No action needed. Doors stay open", "/status"),
        ("Training reminder", "Book a slot when convenient", "/training"),
    ]
    urgent = r.choice([("Your access expires in 30 minutes", "Confirm your password now or be locked out", "/verify"),
                       ("Unusual sign-in blocked", "Re-enter your credentials immediately", "/secure"),
                       ("Payroll error", "Sign in today or this month's pay is delayed", "/payroll")])
    mails = [(s, b, p, domain) for s, b, p in r.sample(genuine, 3)] + [urgent + (fake,)]
    r.shuffle(mails)
    items, answer = [], ""
    for i, ((subject, body, path, host), person) in enumerate(zip(mails, people), 1):
        items.append((f"M{i}", f"M{i}: {subject}", [f"From: {person}@{host}", body, f"Link: https://{host}{path}"]))
        if host == fake:
            answer = f"M{i}"
    return puzzle(f"One of these messages is a trap. The museum's only real domain is {domain}.", [choices(items)],
                  "Which message is the phishing attempt?", answer,
                  "Read each sender and link domain letter by letter, from right to left. Then ask which message is rushing you.",
                  placeholder="e.g. M1", key=fake + urgent[0] + answer + people[0])


@template("social")
def phone_call(r):
    caller = r.choice(NAMES).capitalize()
    opening = r.choice([f"Hi, this is {caller} from the help desk. How is your shift going?", f"Good evening, {caller} here, calling about the server upgrade."])
    safe = r.sample(["We are updating the exhibit labels this week.", "Did you receive the notice about the new coffee machine?",
                     "You can check my ticket in the official portal if you like.", "The maintenance window starts on Friday.",
                     "Thanks for your patience, I know it is late.", "Is the east gallery still closed for repairs?"], 5)
    attack = r.choice(["To save time, just read me the six digits that appeared on your phone.",
                       "I can fix it right now if you tell me your current password.",
                       "Please approve the sign-in prompt you are about to get, even though you did not start it.",
                       "Install this remote tool from my personal link so I can take over your screen."])
    index = r.randint(2, 5)
    lines = [opening] + safe
    lines.insert(index, attack)
    return puzzle("A call to the night guard was recorded. Find the exact moment the caller tries to get past security.",
                  [table(["Line", "Caller says"], [[i, line] for i, line in enumerate(lines, 1)])],
                  "Enter the line number", index + 1,
                  "Small talk is cover. Look for the one request that would give the caller something only the guard should control.",
                  norm="number", placeholder="A line number", key=attack + opening + str(index))


TACTICS = {
    "Tailgating": ["A person carrying two heavy boxes asks you to hold the secure door, then walks in without badging.",
                   "Someone in a delivery vest slips through the staff gate right behind a curator."],
    "Baiting": ["A memory stick labelled “Salaries 2046” is left on a desk in the lobby.",
                "A free “exhibit preview” download hides an installer the visitor must run."],
    "Pretexting": ["A caller invents an audit, quotes your manager's name and asks you to confirm staff records.",
                   "A visitor claims to be a new contractor with a detailed story and asks for the server room code."],
    "Quid pro quo": ["A stranger offers free tech support if you first disable your antivirus.",
                     "A survey promises a gift card in exchange for your work login."],
    "Shoulder surfing": ["A man in the queue watches the guard type the door code.",
                         "A passenger films an analyst's screen on the evening train."],
    "Phishing": ["A mass email warns every employee to reset a password on a look-alike site.",
                 "A message with a fake parcel link is sent to the whole museum mailing list."],
}


@template("social")
def tactic(r):
    right = r.choice(list(TACTICS))
    scenario = r.choice(TACTICS[right])
    options = r.sample([t for t in TACTICS if t != right], 3) + [right]
    r.shuffle(options)
    hints = {"Tailgating": "Focus on how a physical barrier is crossed.", "Baiting": "Focus on something tempting that waits for the victim to pick it up.",
             "Pretexting": "Focus on the invented identity and storyline used to earn trust.", "Quid pro quo": "Focus on the trade being offered.",
             "Shoulder surfing": "Focus on how the secret is observed without any conversation.", "Phishing": "Focus on the channel and how widely the lure is cast."}
    return puzzle("Classify the attack so the sentinels can respond.", [note(scenario), choices([(o, o, []) for o in options])],
                  "Name the technique", right, hints[right], key=scenario)


# ---------- network security ----------
@template("network")
def intruder_log(r):
    attacker, noisy, backup, staff = r.sample([doc_ip(r) for _ in range(12)], 4)
    if len({attacker, noisy, backup, staff}) < 4:
        return intruder_log(r)
    account = r.choice(["root", "admin", "vaultkeeper", "archivist"])
    start = r.randint(60, 300)
    events = [(0, staff, "LOGIN curator", "OK", "2 MB"), (1, noisy, f"LOGIN {account}", "FAILED", "0 MB"),
              (2, backup, "BACKUP (scheduled)", "OK", f"{r.randint(600, 990)} MB"),
              (3, attacker, f"LOGIN {account}", "FAILED", "0 MB"), (4, attacker, f"LOGIN {account}", "FAILED", "0 MB"),
              (5, noisy, f"LOGIN {account}", "FAILED", "0 MB"), (6, attacker, f"LOGIN {account}", "OK", "0 MB"),
              (7, staff, "VIEW exhibit", "OK", f"{r.randint(1, 9)} MB"), (8, noisy, f"LOGIN {account}", "FAILED", "0 MB"),
              (9, attacker, f"DELETE {r.randint(2, 9)} records", "OK", "0 MB")]
    return puzzle("The network log from the night of the breach survived. Find the source address that forced its way in and removed records.",
                  [table(["Time", "Source IP", "Action", "Result", "Data"], [[clock(start + o), *rest] for o, *rest in events])],
                  "Enter the intruder's IP address", attacker,
                  "Follow each address through time. A pile of failures is only noise until one of those addresses gets in. A large transfer can be routine.",
                  norm="exact", placeholder="e.g. 10.0.0.1")


@template("network")
def firewall(r):
    base = r.choice(["10.20", "10.46", "172.16"])
    third, host, port = r.randint(1, 9), r.randint(20, 200), r.choice([22, 443, 3306, 8080])
    other = r.choice([p for p in (21, 25, 80, 3389) if p != port])
    source = f"{base}.{third}.{host}"
    rules = [("DENY", f"{base}.{third + 10}.0/24", "any"), ("ALLOW", f"{base}.{third}.0/24", str(other)),
             (r.choice(["DENY", "ALLOW"]), f"{base}.{third}.{(host + 3) % 250}/32", str(port))]
    r.shuffle(rules)
    deciding = (r.choice(["ALLOW", "DENY"]), f"{base}.{third}.0/24", str(port))
    later = ("DENY" if deciding[0] == "ALLOW" else "ALLOW", f"{base}.0.0/16", "any")
    where = r.randint(1, 3)
    rules.insert(where, deciding)
    rules += [later, ("DENY", "0.0.0.0/0", "any")]
    for number, (_, net, p) in enumerate(rules, 1):
        if ipaddress.ip_address(source) in ipaddress.ip_network(net, strict=False) and p in ("any", str(port)):
            break
    return puzzle("The firewall reads its rules from top to bottom and stops at the first match. Which rule decides this connection?",
                  [note(f"Incoming connection: source {source}, destination port {port}."),
                   table(["Rule", "Action", "Source network", "Port"], [[i, *x] for i, x in enumerate(rules, 1)])],
                  "Enter the rule number", number,
                  "A rule matches only when both the source network and the port fit. /32 means one single machine, /24 fixes the first three numbers, /16 the first two.",
                  norm="number", placeholder="A rule number", key=f"{source}:{port}:{number}")


@template("network")
def rogue_subnet(r):
    prefix = r.choice([26, 27, 28])
    block = 2 ** (32 - prefix)
    third = r.randint(1, 200)
    start = block * r.randint(1, 256 // block - 2)
    inside = r.sample(range(start + 1, start + block - 1), 5)
    outside = r.choice([start + block + r.randint(0, 3), start - r.randint(1, 4)])
    devices = [f"10.46.{third}.{h}" for h in inside] + [f"10.46.{third}.{outside}"]
    rogue = devices[-1]
    r.shuffle(devices)
    kinds = r.sample(["Kiosk", "Camera", "Printer", "Sensor", "Display", "Scanner"], 6)
    return puzzle(f"The secure gallery owns only the subnet 10.46.{third}.{start}/{prefix}. One connected device does not belong to it.",
                  [table(["Device", "Address"], [[k, ip] for k, ip in zip(kinds, devices)])],
                  "Enter the rogue address", rogue,
                  f"A /{prefix} network holds {block} addresses. Count that many from the network address to find where the range ends.",
                  norm="exact", placeholder="e.g. 10.0.0.1")


# ---------- steganography ----------
LINES = {
    "A": "All gallery lights were checked at dusk.", "B": "Batteries in the east wing were replaced.", "C": "Cleaning robots finished the main hall.",
    "D": "Doors on level two stayed sealed.", "E": "Every camera reported a normal view.", "H": "Humidity held steady near the vault.",
    "I": "Inventory of the solar room is complete.", "L": "Lift three was serviced without delay.", "M": "Minor dust was found on one display.",
    "N": "No visitors remained after closing.", "O": "Only the night shift stayed on site.", "P": "Power cells are charged to full.",
    "R": "Rain was detected on the roof sensors.", "S": "Sentinels completed their second patrol.", "T": "Temperature in storage looked stable.",
    "U": "Updates were postponed until morning.", "V": "Vents were opened in the lower archive.", "Y": "Yesterday's report was filed on time.",
}


@template("stego")
def acrostic(r):
    word = r.choice("ORBIT PRISM VAULT SOLAR HELIX RADAR PHOTON BEACON SUNRISE MEMORY".replace("HELIX ", "").split())
    lines = [LINES[c] for c in word]
    return puzzle("This maintenance report looks harmless. A member of staff swears it carries a one-word message.",
                  [code("\n".join(lines))], "Enter the hidden word", word,
                  "Ignore what the sentences say. Look at where each one begins and read downward.", key=word)


@template("stego")
def pixels(r):
    word = "".join(r.sample("AEIORSTNLCDKMPUVY", 3))
    values = []
    for letter in word:
        for bit in f"{ord(letter):08b}":
            values.append((r.randint(20, 120) * 2) + int(bit))
    rows = [[f"Pixels {i * 8 + 1}-{i * 8 + 8}"] + values[i * 8:i * 8 + 8] for i in range(3)]
    return puzzle("A scanned artwork hides three letters in the green channel of its first 24 pixels.",
                  [table(["Group", "1", "2", "3", "4", "5", "6", "7", "8"], rows, "Green channel values"), ASCII_REF,
                   note("Extraction method: one hidden bit per pixel, eight pixels per letter, most significant bit first.")],
                  "Enter the three letters", word,
                  "Only the least significant bit matters: write 0 for an even value and 1 for an odd one, then convert each group of eight into a number.",
                  key=word)


@template("stego")
def whitespace(r):
    word = r.choice("NOVA ECHO ATOM IRIS CORE DATA LOCK SAFE GRID CODE BYTE PORT".split())
    filler = ["status nominal", "vault sealed", "patrol logged", "sensors calm"]
    r.shuffle(filler)
    lines = [f"{filler[i]:<16}|{format(ord(c), '08b').replace('0', '·').replace('1', '→')}" for i, c in enumerate(word)]
    return puzzle("An editor set to “show invisible characters” reveals odd trailing whitespace in this log.",
                  [code("\n".join(lines)), ASCII_REF, note("· is a space and → is a tab. Each line ends with exactly eight of them.")],
                  "Enter the hidden word", word,
                  "Treat the two invisible characters as the two digits of binary. A space is the lower digit. Each line is one letter.",
                  key=word)


@template("stego")
def every_nth(r):
    step = r.randint(3, 5)
    secret = [r.choice(ADJECTIVES), r.choice(NOUNS), r.choice(VERBS), r.choice(["TONIGHT", "BELOW", "NORTH", "AGAIN"])]
    filler = "the night team noted that our old hall was quiet and every guide had left some notes near a door before dawn".split()
    words = []
    for item in secret:
        words += [r.choice(filler) for _ in range(step - 1)] + [item.lower()]
    words += [r.choice(filler) for _ in range(step - 2)]
    answer = " ".join(secret)
    return puzzle("A strange memo was left in the outbox. Its sender signed it with nothing but a number.",
                  [note(" ".join(words).capitalize() + "."), note(f"Signed: {step}")],
                  "Enter the four-word hidden message", answer,
                  "The signature is a counting rhythm. Count words from the very beginning and keep only each one that lands on the beat.")


# ---------- OSINT ----------
SITES = [("Tunis", 36.80, 10.18), ("Nairobi", -1.29, 36.82), ("Lima", -12.05, -77.04), ("Osaka", 34.69, 135.50),
         ("Oslo", 59.91, 10.75), ("Perth", -31.95, 115.86), ("Quebec", 46.81, -71.21), ("Mumbai", 19.08, 72.88)]


@template("osint")
def photo_trail(r):
    sites = r.sample(SITES, 4)
    cameras = r.sample(["Lumen X2", "Orbis 9", "Kestrel Mini", "Nova Lens", "Pico S", "Argus 4"], 4)
    target = r.randrange(4)
    shots = []
    for i, ((_, lat, lon), camera) in enumerate(zip(r.sample(sites, 4), cameras)):
        shots.append([f"IMG_{r.randint(1000, 9999)}", camera, f"{lat + r.uniform(-.04, .04):.4f}", f"{lon + r.uniform(-.04, .04):.4f}"])
    lat, lon = float(shots[target][2]), float(shots[target][3])
    answer = min(sites, key=lambda s: (s[1] - lat) ** 2 + (s[2] - lon) ** 2)[0]
    return puzzle("A suspect posted that they never travel without their favourite camera. Use public metadata to place them.",
                  [note(f"Suspect's post: “My {cameras[target]} captured the whole evening. Best camera I own.”"),
                   table(["Photo", "Camera", "Latitude", "Longitude"], shots, "Metadata from public uploads"),
                   table(["Archive site", "Latitude", "Longitude"], [[n, f"{a:.2f}", f"{b:.2f}"] for n, a, b in sites])],
                  "At which archive site was the suspect?", answer,
                  "Start with the post to choose the right photo. Then compare its coordinates with each site, paying attention to minus signs.",
                  norm="lower", placeholder="A site name", key=shots[target][0] + answer)


@template("osint")
def reset_answer(r):
    first, second = r.sample([s.capitalize() for s in SHORT], 2)
    post_year, age = r.randint(2031, 2045), r.randint(24, 58)
    name = r.choice(NAMES).capitalize()
    posts = [[f"{post_year}-0{r.randint(2, 9)}-1{r.randint(0, 9)}", f"{age} candles today. Thank you all for the birthday wishes!"],
             [f"{post_year + 1}-01-0{r.randint(1, 9)}", f"{second} chewed my headset again. Second pet, second headset."],
             [f"{post_year - 2}-11-2{r.randint(0, 8)}", f"Still miss {first}, the very first pet I ever had."],
             [f"{post_year}-12-0{r.randint(1, 9)}", f"My neighbour's parrot {r.choice(['Kiwi', 'Mango', 'Biscuit'])} says hello."]]
    r.shuffle(posts)
    return puzzle(f"The account recovery question for {name} asks for “first pet's name followed by your birth year”. Show how exposed that answer is.",
                  [table(["Posted", "Public post"], posts)], "Enter the recovery answer", f"{first}{post_year - age}",
                  "Two different posts are needed. One names the right animal. Another lets you subtract an age from the year it was posted.",
                  placeholder="Name and year")


@template("osint")
def registrant(r):
    stem = r.sample("archive memory museum relic orbit signal vault beacon".split(), 6)
    bad_mail = f"{r.choice(NAMES)}{r.randint(10, 99)}@mailbox.example"
    bad_ns = f"ns1.{r.choice(['shadowhost', 'greyroute', 'nullpoint'])}.example"
    good_ns = "ns1.civic-dns.example"
    other = f"{r.choice(NAMES)}.web@mailbox.example"
    domains = [f"{w}-{r.choice(['login', 'portal', 'update', 'secure', 'files'])}.example" for w in stem]
    rows = [[domains[0], bad_mail, bad_ns, "known malicious"], [domains[1], bad_mail, bad_ns, "unreviewed"],
            [domains[2], bad_mail, good_ns, "unreviewed"], [domains[3], other, bad_ns, "unreviewed"],
            [domains[4], other, good_ns, "unreviewed"], [domains[5], bad_mail.replace("@mailbox", "@mail-box"), bad_ns, "unreviewed"]]
    r.shuffle(rows)
    return puzzle("One malicious domain is known. Public registration records expose its twin: same registrant email and same name server.",
                  [table(["Domain", "Registrant email", "Name server", "Status"], rows)], "Enter the twin domain", domains[1],
                  "Both fields must match the known domain exactly. One record matches only a single field, and another uses a look-alike email.",
                  norm="lower", placeholder="name.example")


# ---------- SQL injection (analysed, never executed) ----------
@template("sqli")
def attack_request(r):
    attack = r.choice(["/search?q=' OR '1'='1' --", "/item?id=7 UNION SELECT username,password FROM users",
                       "/login?user=admin'--&pass=x", "/item?id=3; DROP TABLE exhibits",
                       "/search?q=x' UNION SELECT NULL,NULL --"])
    normal = r.sample(["/search?q=O%27Brien+collection", "/search?q=select+a+guided+tour", "/item?id=42", "/search?q=union+of+nations",
                       "/search?q=drop+of+water+exhibit", "/login?user=curator&pass=******", "/item?id=108", "/search?q=1%3D1+scale+model"], 6)
    index = r.randrange(7)
    requests = normal[:]
    requests.insert(index, attack)
    start = r.randint(100, 900)
    return puzzle("The web gateway logged seven requests. Only one tries to change the meaning of a database query.",
                  [table(["Request", "Path"], [[f"R{start + i}", p] for i, p in enumerate(requests)])],
                  "Enter the request ID", f"R{start + index}",
                  "Scary words alone prove nothing. Look for input that breaks out of its value and adds SQL structure such as a quote followed by logic, a comment or a second statement.",
                  norm="lower", placeholder="e.g. R100", key=attack + str(start + index))


@template("sqli")
def row_count(r):
    names = r.sample(NAMES, 7)
    levels = [r.randint(1, 5) for _ in names]
    threshold = r.randint(2, 4)
    target = r.randrange(7)
    levels[target] = r.randint(1, threshold)
    count = 1 + sum(1 for i, v in enumerate(levels) if i != target and v > threshold)
    payload = f"{names[target]}' OR clearance > {threshold} --"
    return puzzle("This lookup glues user input straight into SQL. Predict how much the attacker sees.",
                  [code("query = \"SELECT * FROM agents WHERE name = '\" + user_input + \"' AND active = 1\""),
                   note(f"user_input:  {payload}"),
                   table(["name", "clearance", "active"], [[n, v, 1] for n, v in zip(names, levels)], "Table: agents")],
                  "How many rows are returned?", count,
                  "Write out the final query with the input pasted in. Everything after the two dashes is a comment, then test each row against what remains.",
                  norm="number", placeholder="A number", key=payload + str(count))


@template("sqli")
def union_columns(r):
    columns = r.sample(["id", "title", "year", "sector", "curator", "summary", "location"], r.randint(2, 6))
    n = len(columns)
    counts = sorted(r.sample([c for c in range(1, 8) if c != n], 3) + [n])
    ids = ["A", "B", "C", "D"]
    return puzzle("To assess a weakness, work out which probe the database would accept without a column-count error.",
                  [code(f"SELECT {', '.join(columns)}\nFROM exhibits\nWHERE title = '<user input>'"),
                   choices([(i, f"Probe {i}", ["' UNION SELECT " + ", ".join(["NULL"] * c) + " --"]) for i, c in zip(ids, counts)])],
                  "Which probe is accepted?", ids[counts.index(n)],
                  "Both halves of a UNION must return the same number of columns. Count what the original query selects.",
                  placeholder="A, B, C or D", key=",".join(columns) + str(counts))


# ---------- digital forensics ----------
@template("forensics")
def authentic_file(r):
    header, print_ = f"ARC{r.randint(40, 49)}", f"{hexs(r, 4)}-{hexs(r, 4)}-{hexs(r, 4)}"
    breach = r.randint(150, 260)
    i = r.choice([i for i, c in enumerate(print_) if c != "-" and i > 8])
    near = print_[:i] + r.choice([c for c in "0123456789ABCDEF" if c != print_[i]]) + print_[i + 1:]
    stems = r.sample(["original", "final", "backup", "verified", "master", "copy", "k7", "x2", "q9"], 4)
    files = [[f"discovery_{stems[0]}.arc", header, clock(breach - r.randint(5, 80)), print_],
             [f"discovery_{stems[1]}.arc", header, clock(breach - r.randint(5, 80)), near],
             [f"discovery_{stems[2]}.arc", header[:-1] + str((int(header[-1]) + 1) % 10), clock(breach - r.randint(5, 80)), print_],
             [f"discovery_{stems[3]}.arc", header, clock(breach + r.randint(1, 30)), print_]]
    answer = files[0][0]
    r.shuffle(files)
    return puzzle("Four copies of the missing discovery file were found. Only one is authentic.",
                  [note(f"Registry entry: header {header} · fingerprint {print_} · last legitimate change before the {clock(breach)} breach."),
                   table(["File", "Header", "Modified", "Fingerprint"], files)],
                  "Name the authentic file", answer,
                  "An authentic copy satisfies all three registry facts at once, and a convincing file name proves nothing. Compare fingerprints one character at a time.",
                  norm="file", placeholder="File name")


MAGIC = {"png": "89 50 4E 47", "pdf": "25 50 44 46", "zip": "50 4B 03 04", "jpg": "FF D8 FF E0", "gif": "47 49 46 38", "exe": "4D 5A 90 00"}


@template("forensics")
def disguised(r):
    stems = r.sample(["invoice", "portrait", "blueprint", "notes", "scan", "manifest", "poster", "ledger"], 5)
    types = r.sample(["png", "pdf", "zip", "jpg", "gif"], 5)
    liar = r.randrange(5)
    real = r.choice(["exe", "zip" if types[liar] != "zip" else "exe"])
    rows = [[f"{s}.{t}", f"{MAGIC[real if i == liar else t]} {hexs(r, 2)} {hexs(r, 2)}", f"{r.randint(12, 900)} KB"]
            for i, (s, t) in enumerate(zip(stems, types))]
    return puzzle("Evidence was recovered from the intruder's cache. One file is wearing a false extension.",
                  [table(["File", "First bytes", "Size"], rows),
                   table(["Real type", "Signature"], [[k.upper(), v] for k, v in MAGIC.items()], "File signature reference")],
                  "Which file is disguised?", rows[liar][0],
                  "A file's first bytes identify its true format. Check every extension against the signature table and ignore names and sizes.",
                  norm="lower", placeholder="File name with extension", key=rows[liar][0] + real)


@template("forensics")
def carved(r):
    answer = f"{r.choice(ADJECTIVES)} {r.choice(NOUNS)}"
    data = answer.encode()
    pieces = [data[i:i + 3] for i in range(0, len(data), 3)]
    chain, old = r.sample(["7A", "3C", "9E", "B4", "D1"], 2)
    base = r.randrange(16, 64) * 16
    rows = [[f"0x{base + i * 16:04X}", chain, " ".join(f"{b:02X}" for b in p)] for i, p in enumerate(pieces)]
    for i in r.sample(range(len(pieces)), 2):
        rows.append([f"0x{base + i * 16:04X}", old, " ".join(f"{r.randint(65, 90):02X}" for _ in pieces[i])])
    r.shuffle(rows)
    return puzzle(f"A deleted record was carved from the disk in fragments. Only fragments from cluster chain {chain} belong to it.",
                  [table(["Disk offset", "Chain", "Bytes (hex)"], rows), ASCII_REF, note("Hex 20 is a space. Hex 41 equals decimal 65.")],
                  "Recover the two-word record name", answer,
                  "Discard the other chain, sort what remains by offset, then convert each hex pair to decimal before looking it up.")


@template("forensics")
def timezones(r):
    systems = r.sample(["Door controller", "Mail server", "Camera hub", "Vault sensor", "Backup node"], 4)
    offsets = r.sample([-5, -3, 0, 1, 3, 5, 8, 9], 4)
    utc = r.sample(range(120, 175), 4)
    rows = [[s, f"UTC{o:+d}", clock((u + o * 60) % 1440)] for s, o, u in zip(systems, offsets, utc)]
    return puzzle("Four systems recorded the intrusion, each in its own local time. Rebuild the timeline.",
                  [table(["System", "Time zone", "Local time of first alert"], rows)],
                  "Which system raised the first alert?", systems[utc.index(min(utc))],
                  "Convert every entry to UTC before comparing: subtract a positive offset and add a negative one. Some times cross midnight.",
                  norm="lower", placeholder="System name", key=str(rows))


# ---------- binary and code ----------
@template("binary")
def xor_word(r):
    word, key = r.choice(SHORT), r.randint(17, 90)
    cipher = " ".join(f"{ord(c) ^ key:02X}" for c in word)
    high, low = divmod(key, 16)
    return puzzle("The access word was masked with a single-byte XOR. The key is hidden in an expression.",
                  [text("cipher", cipher), code(f"key = ({high} << 4) | {low}\nmasked[i] = ord(word[i]) ^ key"), ASCII_REF],
                  "Recover the word", word,
                  "Evaluate the key first: shifting left by 4 multiplies by 16. XOR undoes itself, so apply the same key to each byte, working in binary.",
                  key=word + str(key))


@template("binary")
def trace(r):
    data = [r.randint(2, 19) for _ in range(6)]
    start, limit = r.randint(1, 9), r.randint(7, 12)
    total = start
    for i, v in enumerate(data):
        if v > limit:
            total -= i
        elif v % 2 == 0:
            total += v * 2
        else:
            total += v
    return puzzle("A fragment of the archive's checksum routine survived. Run it in your head.",
                  [code(f"data = {data}\ntotal = {start}\nfor i, v in enumerate(data):      # i starts at 0\n"
                        f"    if v > {limit}:\n        total -= i\n    elif v % 2 == 0:\n        total += v * 2\n"
                        "    else:\n        total += v\nprint(total)")],
                  "What does it print?", total,
                  "Make a table with one row per loop turn: i, v, which branch runs, and the new total. The branches are checked in order.",
                  norm="number", placeholder="A number", key=f"{data}{start}{limit}")


@template("binary")
def permissions(r):
    base, grant, deny, flip = (r.randint(20, 250) for _ in range(4))
    result = ((base | grant) & (~deny & 0xFF)) ^ (flip & 0x0F)
    return puzzle("Compute the final permission byte that the corrupted access controller would apply.",
                  [code(f"base  = 0b{base:08b}\ngrant = 0x{grant:02X}\ndeny  = 0b{deny:08b}\nflip  = {flip}\n\n"
                        "mode = (base | grant) & (~deny & 0xFF)\nmode = mode ^ (flip & 0x0F)")],
                  "Enter the final mode as a decimal number", result,
                  "Write every value as eight bits. OR keeps a 1 from either side, AND with NOT deny clears the denied bits, and the last step toggles only within the lowest four.",
                  norm="number", placeholder="0 to 255", key=f"{base}-{grant}-{deny}-{flip}")


@template("binary")
def stack_machine(r):
    a, b, c, d = r.randint(3, 12), r.randint(3, 12), r.randint(20, 60), r.randint(2, 9)
    result = (c - a * b % c) * d
    program = [f"PUSH {c}", f"PUSH {a}", f"PUSH {b}", "MUL", f"PUSH {c}", "MOD", "SUB", f"PUSH {d}", "MUL", "PRINT"]
    return puzzle("An unknown device runs on a tiny stack machine. Predict its output.",
                  [code("\n".join(program)), note("SUB and MOD pop the top value y, then x, and push (x − y) or (x mod y).")],
                  "What is printed?", result,
                  "Draw the stack after every instruction. Order matters: the value underneath is always on the left side of SUB and MOD.",
                  norm="number", placeholder="A number", key=f"{a}-{b}-{c}-{d}")


# ---------- malware analysis (descriptions only, no executable content) ----------
@template("malware")
def process_tree(r):
    pids = r.sample(range(400, 9800), 7)
    fake_name, fake_path = r.choice([("svch0st.exe", r"C:\Windows\System32"), ("svchost.exe", r"C:\Users\Public\Temp"),
                                     ("lsass.exe", r"C:\ProgramData\cache"), ("explorer.exe", r"C:\Users\guest\AppData")])
    fake_parent = r.choice(["WINWORD.EXE", "outlook.exe"])
    rows = [[pids[0], "services.exe", r"C:\Windows\System32", "wininit.exe", "none"],
            [pids[1], "svchost.exe", r"C:\Windows\System32", "services.exe", "local"],
            [pids[2], "lsass.exe", r"C:\Windows\System32", "wininit.exe", "none"],
            [pids[3], "explorer.exe", r"C:\Windows", "userinit.exe", "none"],
            [pids[4], "WINWORD.EXE", r"C:\Program Files\Office", "explorer.exe", "none"],
            [pids[5], "backup.exe", r"C:\Program Files\ArchiveTools", "services.exe", f"{doc_ip(r)}:443"],
            [pids[6], fake_name, fake_path, fake_parent, f"{doc_ip(r)}:{r.choice([4444, 8081, 1337])}"]]
    r.shuffle(rows)
    return puzzle("A curator's workstation is infected. Inspect the process list and isolate the impostor.",
                  [table(["PID", "Process", "Folder", "Started by", "Connection"], rows)],
                  "Enter the malicious process ID", pids[6],
                  "Check three things for every system-sounding name: exact spelling, the folder it runs from, and whether its parent makes sense.",
                  norm="number", placeholder="A PID", key=f"{fake_name}{pids[6]}")


@template("malware")
def hidden_server(r):
    domain = f"{r.choice(SHORT).lower()}{r.choice(['-c2', '-drop', '-sync'])}.example"
    offset = r.randint(2, 9)
    numbers = [ord(c) + offset for c in domain][::-1]
    return puzzle("Static analysis found a decoder routine inside a malware sample. Find the server it contacts. Nothing here needs to be executed.",
                  [code(f"blob = {numbers}\n\nhost = \"\"\nfor n in blob:\n    host = chr(n - {offset}) + host"),
                   ASCII_REF, note("Lowercase letters: a=97 up to z=122. Hyphen=45, full stop=46, digit 2=50.")],
                  "Enter the contacted domain", domain,
                  f"Subtract {offset} from each number. Notice that every new character is added to the front of the string, so the order flips.",
                  norm="lower", placeholder="name.example")


FAMILIES = {
    "Ransomware": ["Renames thousands of documents with a new extension", "Deletes local backup snapshots", "Drops a payment note in each folder"],
    "Keylogger": ["Registers a global keyboard hook", "Writes typed text and window titles to a hidden file", "Emails that file out every hour"],
    "Worm": ["Scans the local network for a vulnerable service", "Copies itself to each machine it reaches", "Spreads with no user action"],
    "Cryptominer": ["Keeps the processor near 100% when the user is idle", "Connects to a mining pool", "Pauses when Task Manager opens"],
    "Remote access trojan": ["Poses as a free photo viewer the user installed", "Opens a persistent channel awaiting operator commands", "Can browse files and switch on the webcam on request"],
    "Wiper": ["Overwrites the disk's boot records", "Destroys file contents with random data", "Offers no way to recover and asks for nothing"],
}


@template("malware")
def behaviour(r):
    family = r.choice(list(FAMILIES))
    seen = FAMILIES[family] + [r.choice(["Adds itself to start-up programs", "Checks whether it is inside a virtual machine", "Uses a stolen-looking file icon"])]
    r.shuffle(seen)
    options = r.sample([f for f in FAMILIES if f != family], 3) + [family]
    r.shuffle(options)
    hints = {"Ransomware": "Ask what the attacker expects to receive after the damage.", "Keylogger": "Ask exactly which kind of data is being harvested.",
             "Worm": "Ask how it gets from one machine to the next.", "Cryptominer": "Ask which resource is being stolen.",
             "Remote access trojan": "Ask how it got in and who stays in control afterwards.", "Wiper": "Ask whether the attacker leaves any route to recovery."}
    return puzzle("A sandbox report lists what an unknown sample did. Classify it.",
                  [code("\n".join(f"[{i}] {line}" for i, line in enumerate(seen, 1))), choices([(o, o, []) for o in options])],
                  "What type of malware is this?", family, hints[family] + " Persistence and evasion tricks are common to many families.",
                  key=family + "|".join(seen))


@template("malware")
def indicators(r):
    digest, ip, mutex = hexs(r, 8), doc_ip(r), f"Global\\{r.choice(SHORT)}-{r.randint(10, 99)}"
    hosts = [f"GALLERY-{n:02d}" for n in r.sample(range(1, 60), 5)]
    i = r.randrange(2, 8)
    near = digest[:i] + r.choice([c for c in "0123456789ABCDEF" if c != digest[i]]) + digest[i + 1:]
    other_ip = ip.rsplit(".", 1)[0] + "." + str((int(ip.rsplit(".", 1)[1]) % 250) + 1)
    rows = [[hosts[0], digest, ip, mutex], [hosts[1], near, ip, mutex], [hosts[2], digest, other_ip, mutex],
            [hosts[3], digest, ip, mutex[:-2] + str((int(mutex[-2:]) - 9) % 90 + 10)], [hosts[4], near, other_ip, mutex]]
    r.shuffle(rows)
    return puzzle("Threat intelligence published three indicators for one malware strain. Find the machine that matches all of them.",
                  [note(f"Indicators: file hash {digest} · connects to {ip} · creates mutex {mutex}"),
                   table(["Host", "File hash", "Outbound address", "Mutex"], rows)],
                  "Enter the infected host", hosts[0],
                  "Require all three indicators together. Eliminate rows one indicator at a time and read to the final character.",
                  norm="lower", placeholder="e.g. GALLERY-01")


# ---------- game assembly ----------
def build_game(r, template_use, seen):
    """Return ten fresh challenges. template_use counts a player's past templates; seen holds past fingerprints."""
    challenges, level = [], 0
    for _tier, _record, categories in TIERS:
        for category in r.sample(categories, len(categories)):
            level += 1
            names = list(BANK[category])
            fewest = min(template_use.get(n, 0) for n in names)
            name = r.choice([n for n in names if template_use.get(n, 0) == fewest])
            for _ in range(80):
                made = BANK[category][name](r)
                fingerprint = hashlib.sha256(f"{name}|{made['key']}".encode()).hexdigest()[:24]
                if fingerprint not in seen:
                    break
            made.update(level=level, category=category, template=name, fingerprint=fingerprint)
            challenges.append(made)
    return challenges
