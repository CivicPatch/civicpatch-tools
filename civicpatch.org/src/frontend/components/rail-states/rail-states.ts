// Every state as a flat list in the rail, "all states" first: one of them picked, as the rail's
// other one-of-many filters are. Emits `state-change` with the code, empty for all, the same event
// the state dropdown sends, so a page can swap one for the other.

import { component, useEffect, useState } from "haunted";
import { fetchJurisdictionStates } from "../../api.js";
import { RailFilterChoice, RailFilterGroup } from "../section-nav/index.js";
import { hostDispatch } from "../../utils/host-dispatch.js";

const STATE_CHANGE_EVENT = "state-change";
const RAIL_NAME = "state";

interface StateOption {
  code: string;
  name: string;
}

type RailStatesHost = HTMLElement & {
  selected: string;
};

function RailStates(host: RailStatesHost) {
  const selected = (host.selected ?? "").toLowerCase();
  const [states, setStates] = useState<StateOption[]>([]);

  useEffect(() => {
    fetchJurisdictionStates()
      .then((loaded: StateOption[]) => setStates(loaded ?? []))
      .catch(() => setStates([]));
  }, []);

  const pick = (code: string) => hostDispatch(host, STATE_CHANGE_EVENT, { state: code });

  return RailFilterGroup(RAIL_NAME, [
    RailFilterChoice(RAIL_NAME, { label: "all states", checked: selected === "", onChange: () => pick("") }),
    ...states.map((state) =>
      RailFilterChoice(RAIL_NAME, {
        label: state.name,
        checked: state.code.toLowerCase() === selected,
        onChange: () => pick(state.code.toLowerCase()),
      }),
    ),
  ]);
}

customElements.define(
  "civ-rail-states",
  component(RailStates as unknown as () => unknown, { useShadowDOM: false }),
);
