## 1. Think Before Coding

Before implementing:
- Never implement features based on assumptions. If requirements are ambiguous, ask me. 
- If multiple interpretations exist, present them – don't pick silently.
- If a simpler approach exists, say so.
- Explain significant technical decisions.

## 2. Simplicity First

- Minimum, short code that solves the problem.
- No overly complex code.
- No features beyond what was asked.
- No abstractions for single-use code.
- No unnecessary dependencies.
- No error handling for impossible scenarios.
- If you wrote 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Editing

- Touch only what you must.
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unused, unrelated dead code, mention it – don't delete it.
- Remove imports/variables/functions that YOUR changes made unused.
- At the end of your answer, always shortly state what you changed.

## 4. Execution

- Verify that implementations actually work before considering a task complete.

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```