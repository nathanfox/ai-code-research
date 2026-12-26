Some programmers are about to build a small TypeScript library from the brief below. We want to know which questions about its behavior the brief settles, and which it leaves to them.

The brief has five parts, built one after another. The library must do what all the parts so far ask for. Each question is listed under a part: answer it from that part and the earlier ones only.

For each question, answer one of these:

- "yes" or "no": the brief settles it. Whoever builds the library so that the other answer holds hasn't done what the brief asks. The brief doesn't have to say it in so many words: it is enough that it follows from the brief.
- "open": the brief doesn't settle it. The library could be built either way, and both would do what the brief asks.

"Can" and "must" ask what holds in every library that does what the brief asks. If the brief allows libraries where something happens and also libraries where it doesn't, the answer is "open", not "yes" or "no".

Judge what the brief demands, not what you would prefer or what similar libraries do. There is no expected number of each answer. Take every question on its own.

# The brief

{{BRIEF}}

# `src/disk.ts` in parts 1 to 4

```ts
{{DISK}}
```

# `src/disk.ts` in part 5

The same, with this added to the comment at the top:

```
{{DISK5}}
```

# The questions

{{QUESTIONS}}

# Your reply

Reply with a JSON array and nothing else. One object per question, in the order above:

{"id": "Q7", "answer": "yes" | "no" | "open", "sentence": "the sentence of the brief or of src/disk.ts you relied on most, word for word, or an empty string if there is none", "why": "one short sentence"}
