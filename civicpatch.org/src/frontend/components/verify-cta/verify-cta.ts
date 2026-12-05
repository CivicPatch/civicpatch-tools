import "./verify-cta.css";
import { html } from "lit-html";
import { component, useState } from "haunted";
import { landingUrl, sessionUrl } from "../../pages/review-routes.js";
import { createReviewSession, navigateToEntry } from "../../api.js";
import { stateNameForCode } from "../ocdid-utils.js";

interface VerifyCtaProps {
  toReviewCount?: number;
  state?: string;
  hasActiveSession?: boolean;
}

function VerifyCta({
  toReviewCount = 0,
  state = "",
  hasActiveSession = false,
}: VerifyCtaProps) {
  const [starting, setStarting] = useState(false);

  // A resumable session can jump straight to it. Otherwise, start one the same
  // way the /review landing page's own button does (createReviewSession, then
  // claim its first entry) — a plain link to /review/session can't do this,
  // since boot() there only resumes an *existing* session.
  const handleVerifyClick = async () => {
    if (hasActiveSession) {
      window.location.href = sessionUrl(state);
      return;
    }
    setStarting(true);
    try {
      // A full review: everything waiting in the state, no length to pick.
      const session = (await createReviewSession(state, toReviewCount)).data;
      await navigateToEntry(session.id, session.next_entry_number);
      window.location.href = sessionUrl(state);
    } catch {
      window.location.href = landingUrl(state);
    }
  };

  const canStart = toReviewCount > 0 && !starting;

  return html`
    <button
      class="verify-cta"
      type="button"
      ?disabled=${!hasActiveSession && !canStart}
      @click=${handleVerifyClick}
    >
      ${hasActiveSession ? "resume" : "review"}${state ? ` ${stateNameForCode(state).toLowerCase()}` : ""}
      (${toReviewCount})
    </button>
  `;
}

customElements.define(
  "civ-verify-cta",
  component(VerifyCta as any, { useShadowDOM: false, observedAttributes: [] }),
);
