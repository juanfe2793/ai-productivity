---
name: refine
description: Turn a rough idea, issue or ticket into a testable spec with the refiner agent, without writing any code.
argument-hint: "<idea, issue number or ticket text>"
disable-model-invocation: true
---

Run the `refiner` agent on this request and nothing else:

$ARGUMENTS

Then show me its spec: goal, acceptance criteria, slices, test plan, assumptions and open questions, and its final verdict. Don't start coding. If it ends in `NEEDS ANSWERS`, list the questions with its suggested answers so I can reply.
