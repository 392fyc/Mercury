# Argus notes

Read this when an Argus run fails, or when you need the source or the limits of what the
[PR procedure](pr-procedure.md) says about Argus.

## When a run fails

Argus can report that a run failed, for example that the model call timed out.

1. Do not comment `@argus-review review` again with nothing changed. The same run can fail the same way, and a failed
   run may still be billed.
2. Find the cause first, for example the size of the diff or a limit of Argus itself.
3. If you can change something that addresses the cause, change it and run once more. For a model call that timed out,
   the change can be one of two settings that Argus takes for a single run. Use one of them, and say in the pull request
   which:
   - `@argus-review review --config.ai_timeout=<seconds>`, from 60 to 900. A longer timeout reserves more of the budget.
   - `@argus-review review --config.reasoning_effort=<level>`, with a lower level the deployment allows, for example
     `medium`.

   Argus refuses any other setting in the comment before it calls the model.
4. If nothing can be changed, or that run fails too, write the failure and its cause in the pull request and continue as
   for a review that did not arrive. When the review matters for this pull request, ask the user instead whether to pay
   for another run.

## What the Argus README says

The [Mercury Argus README](https://github.com/392fyc/Argus/blob/master/README.md) describes the Mercury deployment, not
every Argus installation:

- Reviews are advisory GitHub comments. They never approve or block a merge.
- A review runs on request with `@argus-review review`. Opening a pull request or pushing starts nothing, although a
  repository setting can enable a push trigger.
- Every run costs money. The deployment owner sets a spend cap.
- Argus writes as `argus-review[bot]`.
- A prior finding is not repeated when a person replies or Argus judges a reply. Whether a reply alone starts that
  judging, and how quickly, is not documented there: **unverified**.
