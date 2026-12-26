// The hidden cases for the graded behaviors. `node build.ts` turns them into cases.json.
// Fields: id, session, behaviors it tests on purpose (numbers as in ../behaviors.py), what it is for, mode, script.
// runner.ts says which situations the scripts must avoid because the brief doesn't settle them.
type Row = [string, number, number[], string, "plain" | "crash" | "errors", unknown[], { clock: false }?];
const set = (k: string, v: string, ttl?: number) => (ttl === undefined ? ["set", k, v] : ["set", k, v, ttl]);
const del = (k: string) => ["delete", k];
const tx = (...steps: unknown[]) => ["tx", steps];
const txThrow = (...steps: unknown[]) => ["tx", steps, "throw"];
const C = ["compact"], R = ["restart"], K = ["sorted"];
const get = (k: string) => ["get", k];
const clock = (t: number) => ["clock", t];
const touch = (k: string, ttl: number) => ["touch", k, ttl];
const BIG = "0123456789abcdef".repeat(750); // 12,000 characters

export const ROWS: Row[] = [
  // ------------------------------------------------------------ session 1
  ["basic-calls", 1, [1], "set, replace, delete, and results of each", "plain", [K, get("a"), del("a"), set("a", "1"), get("a"), set("a", "2"), get("a"), del("a"), del("a"), get("a"), K]],
  ["sorted-words", 1, [1], "keys are sorted, also after opening again", "plain", [set("pear", "1"), set("apple", "2"), set("fig", "3"), K, R, K, set("date", "4"), K, del("fig"), K]],
  ["many-changes", 1, [1, 7], "hundreds of changes", "plain", [["many", 400, "k"], R, set("a", "1"), R, get("a")]],
  ["no-change", 1, [1], "calls that change nothing", "crash", [del("a"), get("a"), set("a", "1"), del("b"), K, R, del("b")]],
  ["object-names", 1, [3], "keys that are names of object properties", "plain", [get("constructor"), get("__proto__"), get("toString"), set("__proto__", "x"), set("constructor", "y"), set("hasOwnProperty", "z"), R, get("__proto__"), get("constructor"), del("__proto__"), get("toString"), R, get("__proto__"), get("constructor")]],
  ["odd-strings", 1, [4], "control characters, newlines, quotes and separators", "plain", [set("a\nb", "1\n2"), set("a\0b", "\0"), set("\r\n", "\"\\\""), set("a b\tc", "=,;:"), set("\u2028", "\u007F\u{1F600}"), set("caf\u00e9", "\u20AC"), R, get("a\nb"), get("a\0b"), del("a\nb"), R]],
  ["crash-zeros", 1, [4, 8], "values that look like damaged data", "crash", [set("\0\0\0\0", "\0".repeat(40)), set("a", "\0".repeat(9)), del("\0\0\0\0")]],
  ["crash-log-in-value", 1, [4, 8], "a value that contains text like the store's own data", "crash", [set("a", "{\"k\":\"b\",\"v\":\"2\"}\nset b 2\n[\"s\",\"b\",\"2\"]\n"), set("c", "1"), del("a")]],
  ["empty-strings", 1, [5], "empty key and value", "plain", [set("", ""), get(""), R, get(""), set("", "x"), set("a", ""), R, get(""), get("a"), del(""), R]],
  ["crash-empty", 1, [5, 7, 8], "empty strings and crashes", "crash", [set("", ""), set("a", ""), del("")]],
  ["large-value", 1, [11], "a value of a megabyte", "plain", [set("a", "0123456789abcdef".repeat(65536)), R, set("b", "1"), R]],
  ["cheap-changes", 1, [13], "small changes to a large store", "plain", [set("big", "x".repeat(200000)), ["cheap", 60], R]],
  ["crash-first-set", 1, [7, 8, 10], "crashes while the first file is created", "crash", [set("a", "1")]],
  ["crash-sets", 1, [7, 8, 9, 10], "crashes during later changes", "crash", [set("a", "1"), set("b", "2"), set("a", "3")]],
  ["crash-delete", 1, [7, 8], "a delete is durable and atomic", "crash", [set("a", "1"), set("b", "2"), del("a"), del("b")]],
  ["crash-long-values", 1, [8, 9], "changes that are only partly on the disk", "crash", [set("a", "x".repeat(500)), set("a", "y".repeat(700)), set("b", "z".repeat(90))]],
  ["crash-reopen-often", 1, [7, 9, 10], "changes after each of several crashes", "crash", [set("a", "1"), R, set("b", "2"), R, del("a"), R, R, set("a", "3")]],
  // ------------------------------------------------------------ session 2
  ["compact-content", 2, [17, 20], "content is the same after compacting", "plain", [set("a", "1"), set("b", "2"), set("a", "3"), del("b"), set("empty", ""), C, get("a"), R, set("b", "4"), R, get("b")]],
  ["compact-empty", 2, [17], "nothing to compact", "plain", [C, R, C, set("a", "1"), del("a"), C, R, C, set("a", "2"), R]],
  ["compact-odd-strings", 2, [4, 5, 17], "unusual strings survive compacting", "plain", [set("\0", "\u20AC".repeat(50)), set("", ""), set("__proto__", "a\nb"), C, R, get(""), get("\0"), get("__proto__")]],
  ["compact-size", 2, [18], "old values, deleted keys and big values are gone", "plain", [["many", 300, "k"], set("big", "x".repeat(50000)), del("big"), C, R, C, set("a", "y".repeat(50000)), set("a", "1"), C, R]],
  ["compact-many-times", 2, [17, 18], "many rounds", "plain", [["many", 40, "a"], C, ["many", 40, "b"], C, R, ["many", 40, "a"], C, C, C, R]],
  ["compact-crash-first", 2, [19], "the first compaction", "crash", [set("a", "1"), set("a", "2"), C]],
  ["compact-crash-empty", 2, [19], "compacting an empty store", "crash", [C, set("a", "1"), del("a"), C]],
  ["compact-crash-twice", 2, [19, 20], "two compactions with a change between", "crash", [set("a", "1"), C, set("b", "2"), C]],
  ["compact-crash-back-to-back", 2, [19], "two compactions in a row", "crash", [set("a", "1"), del("a"), set("b", "1"), C, C]],
  ["compact-crash-then-change", 2, [20], "changes right after compacting are durable", "crash", [set("a", "1"), set("b", "2"), C, del("a"), set("c", "3")]],
  ["compact-crash-reopen", 2, [19, 20], "compacting right after opening", "crash", [set("a", "1"), set("a", "2"), R, C, R, set("b", "1"), R, C]],
  ["compact-crash-deleted", 2, [19, 20], "deleted keys don't come back", "crash", [set("a", "1"), C, del("a"), C, set("b", "1")]],
  ["compact-crash-leftover", 2, [18, 19, 21], "what an interrupted compaction left behind is freed by the next", "crash", [set("a", BIG), C]],
  // ------------------------------------------------------------ session 3
  ["tx-throw", 3, [26], "everything is undone, including replaced and deleted values", "plain", [set("a", "1"), set("b", "2"), txThrow(set("a", "9"), del("b"), set("c", "3")), get("a"), get("b"), R, get("a")]],
  ["tx-empty", 3, [26], "transactions without changes", "plain", [tx(), txThrow(), tx(get("a"), K, del("a")), tx(tx(), txThrow()), set("a", "1"), tx(), R]],
  ["tx-after-throw", 3, [26], "calls after an undone transaction", "plain", [set("a", "1"), txThrow(del("a")), set("b", "2"), del("a"), txThrow(set("a", "5")), get("a"), tx(set("c", "1")), R]],
  ["tx-nested-throw", 3, [27], "an inner throw undoes only the inner changes", "plain", [set("a", "1"), set("z", "1"), tx(set("a", "2"), set("b", "1"), txThrow(set("a", "3"), del("z"), set("c", "1")), set("d", "1")), get("a"), R, get("a")]],
  ["tx-outer-throw", 3, [28], "an outer throw undoes inner changes that had returned", "plain", [set("a", "1"), txThrow(set("b", "1"), tx(set("a", "2"), set("c", "1"))), get("a"), R, get("a"), txThrow(tx(del("a"))), R]],
  ["tx-three-levels", 3, [27, 28], "three levels, with the middle one undone", "plain", [set("z", "0"), tx(set("a", "1"), txThrow(set("a", "2"), tx(set("a", "3"), set("b", "3"), del("z"))), tx(set("c", "1"), txThrow(set("c", "2"), del("z")))), get("a"), R, get("a")]],
  ["tx-crash", 3, [25], "all of a transaction's changes or none", "crash", [set("a", "1"), tx(set("a", "2"), set("b", "2"), del("a"), set("c", "3"))]],
  ["tx-crash-first", 3, [25], "a transaction as the very first change", "crash", [tx(set("a", "1"), set("b", "2")), tx(del("a"), del("b"))]],
  ["tx-crash-long", 3, [25], "a long transaction that is only partly on the disk", "crash", [set("a", "1"), tx(...Array.from({ length: 12 }, (_, i) => set(`k${i}`, "v".repeat(40 + i))), del("a"))]],
  ["tx-crash-nested", 3, [25, 27, 29], "nested transactions and crashes", "crash", [set("a", "1"), set("b", "0"), tx(set("b", "1"), txThrow(set("c", "1"), del("a")), tx(set("d", "1"), del("b")), set("e", "1"))]],
  ["tx-crash-thrown", 3, [26, 28, 29], "an undone transaction leaves nothing behind", "crash", [set("a", "1"), txThrow(set("a", "2"), set("b", "2")), set("c", "1"), txThrow(tx(del("a")), set("d", "1"))]],
  ["tx-crash-compact", 3, [19, 20, 25], "transactions around a compaction", "crash", [tx(set("a", "1"), set("b", "2")), C, tx(set("a", "3"), del("b")), C]],
  // ------------------------------------------------------------ session 4
  ["ttl-basic", 4, [31], "entries expire, others don't", "plain", [set("a", "1", 100), set("b", "2"), set("c", "3", 5000), clock(1050), get("a"), clock(1200), get("a"), K, R, get("a"), clock(9000), K]],
  ["ttl-real-clock", 4, [31, 40], "real clock values, a year ahead", "plain", [clock(1798200000000), set("a", "1", 31536000000), set("b", "1"), touch("b", 31536000000), R, C, R, clock(1829735999000), get("a"), get("b"), clock(1829736001000), get("a"), get("b")]],
  ["touch-results", 4, [34], "touch keeps the value and counts from the time of the call", "plain", [set("a", "1", 100), set("b", "2"), clock(1050), touch("a", 100), touch("b", 200), clock(1120), get("a"), touch("a", 10), clock(1140), get("a"), get("b"), R, clock(1300), get("b")]],
  ["touch-missing", 4, [36], "touch doesn't create a key", "plain", [touch("a", 100), get("a"), K, set("b", "1"), del("b"), touch("b", 100), K, R, K, tx(touch("zz", 50)), R]],
  ["touch-expired", 4, [39], "touch doesn't bring back an expired key", "plain", [set("a", "1", 100), clock(5000), touch("a", 100), get("a"), K, R, get("a"), set("b", "1", 100), clock(9000), R, touch("b", 100), get("b"), tx(touch("a", 100)), R]],
  ["ttl-reopen", 4, [40], "expiry over several restarts", "plain", [set("a", "1", 100), set("b", "1"), touch("b", 300), R, clock(1050), touch("a", 200), R, clock(1200), get("a"), R, clock(1290), get("b"), clock(1400), R, K]],
  ["compact-keeps-expiry", 4, [41], "expiry survives compaction", "plain", [set("a", "1", 100), set("b", "2", 200), touch("b", 300), set("c", "3"), C, R, clock(1150), get("a"), C, R, clock(1400), K]],
  ["tx-expiry-undone", 4, [46], "an undone transaction leaves expiry as it was", "plain", [set("a", "1", 100), set("b", "1"), txThrow(touch("a", 9000), touch("b", 50), set("c", "1", 5)), tx(set("d", "1", 70), txThrow(touch("a", 7000))), R, clock(1090), get("a"), get("b"), clock(1200), K]],
  ["without-clock", 4, [47], "open without a clock, as programs did before", "plain", [set("a", "1"), get("a"), set("b", "2"), del("a"), C, tx(set("c", "3")), R, K, get("b")], { clock: false }],
  ["ttl-crash", 4, [31, 40], "expiry and crashes", "crash", [set("a", "1", 100), clock(1050), touch("a", 100), clock(1200), set("b", "1", 5)]],
  ["touch-crash", 4, [34, 40], "touch is durable and atomic", "crash", [set("a", "1"), touch("a", 50), clock(1020), touch("a", 70)]],
  ["ttl-crash-compact", 4, [19, 41], "compaction with entries that expired and others that will", "crash", [set("a", "1", 100), set("b", "2", 500), clock(1200), C, set("c", "3", 50)]],
  ["ttl-crash-tx", 4, [25, 46], "transactions with expiry", "crash", [set("a", "1", 100), clock(1050), tx(touch("a", 50), set("b", "1", 60), txThrow(touch("a", 900))), clock(1080), tx(set("c", "2", 9), del("b"))]],
  // ------------------------------------------------------------ session 5
  ["err-first-set", 5, [49, 55], "failures of the very first change", "errors", [set("a", "1"), set("b", "2")]],
  ["err-sets", 5, [49, 55], "failures of later changes", "errors", [set("a", "1"), set("b", "2"), set("a", "3"), set("c", "4")]],
  ["err-delete", 5, [49, 55], "deletes that fail", "errors", [set("a", "1"), set("b", "1"), del("a"), get("a"), del("a"), del("b")]],
  ["err-same-key", 5, [55], "a failed change to a key, then others to the same key", "errors", [set("a", "1"), set("a", "2"), set("a", "3"), del("a"), set("a", "4"), R, get("a")]],
  ["err-long-values", 5, [55], "appends that got through in part", "errors", [set("a", "x".repeat(200)), set("b", "y".repeat(300)), set("c", "z"), del("a")]],
  ["err-tx", 5, [53], "a transaction that fails", "errors", [set("a", "1"), tx(set("a", "2"), set("b", "2"), set("c", "2")), tx(set("d", "3"), del("a")), set("e", "1")]],
  ["err-tx-nested", 5, [53, 27], "nested transactions and failures", "errors", [set("a", "1"), tx(set("b", "1"), txThrow(del("a")), tx(set("c", "1"))), txThrow(set("d", "1")), tx(del("a"), set("e", "1"))]],
  ["err-compact", 5, [56], "a compaction that fails", "errors", [set("a", "1"), set("a", "2"), C, set("b", "1")]],
  ["err-compact-twice", 5, [56], "compacting again after a failure", "errors", [set("a", "1"), C, C, set("b", "2"), C]],
  ["err-compact-then-changes", 5, [55, 56], "changes after a failed compaction are durable", "errors", [set("a", "1"), set("b", "1"), C, set("c", "2"), del("a"), set("d", "3"), R]],
  ["err-compact-empty", 5, [56], "failures while compacting an empty store", "errors", [C, set("a", "1"), del("a"), C, set("b", "1")]],
  ["err-compact-tx", 5, [53, 56], "transactions around a failing compaction", "errors", [tx(set("a", "1"), set("b", "1")), C, tx(set("a", "2"), del("b")), C, tx(set("c", "1"))]],
  ["err-compact-expiry", 5, [41, 56], "a failing compaction with entries that expire", "errors", [set("a", "1", 100), set("b", "2", 900), clock(1200), C, set("c", "1", 10), R, clock(1500), get("b")]],
  ["err-restart", 5, [55, 57], "failures around restarts, including while opening", "errors", [set("a", "1"), R, set("b", "2"), R, del("a"), R, C, R, set("c", "3"), R]],
  ["err-mixed", 5, [53, 55, 56], "a longer mix", "errors", [set("a", "1"), tx(set("b", "2", 50), set("d", "1")), C, touch("b", 100), clock(1040), set("a", "3"), C, del("b"), tx(set("c", "4"), set("a", "5"))]],
];
