// Capy native plugin hooks: EFE lifecycle auto-continuation.
// Static literal declarations only (no spreads): sessionStart, userPrompt, beforeCompact.
// Fail-open: never blocks a prompt, never calls the network, never executes target-project code.
import { definePlugin } from "@capy/plugin-sdk";
import {
  buildCompactContext,
  buildPromptContext,
  buildSessionContext,
} from "./efe-auto-trigger-core.js";

function safeContext(builder, first, second) {
  try {
    const context = builder(first, second);
    return context ? { context } : undefined;
  } catch {
    return undefined;
  }
}

export default definePlugin({
  name: "efe",
  hooks: {
    sessionStart: [
      {
        id: "efe-active-session-context",
        description: "Inject short EFE lifecycle stage and next action when the project is EFE-active",
        timeoutSeconds: 10,
        run(event, ctx) {
          return safeContext(buildSessionContext, ctx && ctx.repoDir);
        },
      },
    ],
    userPrompt: [
      {
        id: "efe-active-prompt-router",
        description: "Route follow-up prompts to EFE skills using current project stage without blocking",
        timeoutSeconds: 10,
        run(event, ctx) {
          return safeContext(buildPromptContext, ctx && ctx.repoDir, event && event.text);
        },
      },
    ],
    beforeCompact: [
      {
        id: "efe-active-compact-preserve",
        description: "Preserve EFE lifecycle stage and next action across context compaction",
        timeoutSeconds: 10,
        run(event, ctx) {
          return safeContext(buildCompactContext, ctx && ctx.repoDir);
        },
      },
    ],
  },
});
