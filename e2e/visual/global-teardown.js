import { teardownE2eFixtures } from "../fixtures/db.js";

export default async function globalTeardown() {
  await teardownE2eFixtures();
}
