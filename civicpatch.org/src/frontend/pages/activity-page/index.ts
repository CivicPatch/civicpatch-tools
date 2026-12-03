import "../../components/panel/panel.css";
import { html } from "lit-html";
import { component, useState, useEffect } from "haunted";
import { ref } from "lit/directives/ref.js";
import { fetchActivities, fetchActivityCounts } from "../../api.js";
import { Pagination } from "../../components/pagination/index.js";
import { usePagerRef } from "../../hooks/use-pager-ref.js";
import {
  PageLinks,
  ACTIVITY_SECTION,
  ACTIVITIES_PATH,
  RailFilterGroup,
  RailFilterChoice,
  RailFilterCheck,
} from "../../components/section-nav/index.js";
import "./activity-page.css";
import { useAuth } from "../../hooks/useAuth.js";
import {
  ACTIVITY_KINDS,
  ACTIVITY_WHO,
  ActivityWho,
  type ActivityKindKey,
  type ActivityLine,
  type ActivityLineCounts,
  type ActivityWhoKey,
} from "../../schemas/activity-line.js";
import { renderActivityLines } from "./activity-lines.js";

const PER_PAGE = 50;
const WHO_NAME = "activity-who";
const KIND_NAME = "activity-kind";

function ActivityPage() {
  const { permissions } = useAuth();
  const canViewProfiles = !!permissions?.can_manage_roles;
  const [lines, setLines] = useState<ActivityLine[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [who, setWho] = useState<ActivityWhoKey>(ActivityWho.PEOPLE);
  const [kinds, setKinds] = useState<ActivityKindKey[]>(ACTIVITY_KINDS);
  const [counts, setCounts] = useState<ActivityLineCounts | null>(null);
  const { listRef, scrollToTop } = usePagerRef<HTMLElement>();

  useEffect(() => {
    fetchActivityCounts({ who, kinds })
      .then((r) => setCounts(r.data))
      .catch(console.error);
  }, [who, kinds]);

  useEffect(() => {
    // The API reads no kinds as every kind, so none picked must show nothing rather than ask.
    if (!kinds.length) {
      setLines([]);
      setTotal(0);
      setTotalPages(1);
      return;
    }
    fetchActivities({ who, kinds, page, perPage: PER_PAGE })
      .then((r) => {
        setLines(r.data || []);
        setTotal(r.total_items || 0);
        setTotalPages(r.total_pages || 1);
      })
      .catch(console.error);
  }, [page, who, kinds]);

  const pickWho = (next: ActivityWhoKey) => {
    setWho(next);
    setPage(1);
  };
  const toggleKind = (kind: ActivityKindKey) => {
    setKinds(kinds.includes(kind) ? kinds.filter((each) => each !== kind) : [...kinds, kind]);
    setPage(1);
  };

  // Built once for the top and bottom; a page change returns the list to its top either way.
  const pager = Pagination({
    page,
    totalPages,
    onPrevious: () => {
      setPage(page - 1);
      scrollToTop();
    },
    onNext: () => {
      setPage(page + 1);
      scrollToTop();
    },
    perPage: PER_PAGE,
    onPerPageChange: undefined,
  });

  return html`
    <main class="activity-page page-content" data-layout="mux">
      ${PageLinks("activities", ACTIVITY_SECTION, ACTIVITIES_PATH)}
      <div class="sectioned">
        <div class="sectioned__rail">
          <div class="rail-filters">
            ${RailFilterGroup(
              "who",
              ACTIVITY_WHO.map((option) =>
                RailFilterChoice(WHO_NAME, {
                  label: option,
                  count: counts?.who[option],
                  checked: who === option,
                  onChange: () => pickWho(option),
                }),
              ),
            )}
            ${RailFilterGroup(
              "kind",
              ACTIVITY_KINDS.map((kind) =>
                RailFilterCheck(KIND_NAME, {
                  label: kind,
                  count: counts?.kinds[kind],
                  checked: kinds.includes(kind),
                  onChange: () => toggleKind(kind),
                }),
              ),
            )}
          </div>
        </div>
        <div class="secbody">
          <div class="activity-page__section" ${ref(listRef)}>
            <div class="page-head">
              <h1 class="page-head__title">Activities</h1>
              <span class="page-head__desc">${total} ${total === 1 ? "line" : "lines"}, newest first</span>
              ${pager}
            </div>
            ${renderActivityLines(lines, canViewProfiles, new Date())}
            ${pager}
          </div>
        </div>
      </div>
    </main>
  `;
}

customElements.define(
  "activity-page",
  component(ActivityPage, { useShadowDOM: false }),
);
