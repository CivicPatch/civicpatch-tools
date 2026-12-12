export type PopupAnchors = { trigger: string; popup: string };

export const popupAnchors = (id: string): PopupAnchors => ({
  trigger: `anchor-name: --${id}`,
  popup: `position-anchor: --${id}`,
});
