import { seedE2eFixtures } from "../fixtures/db.js";

export default async function globalSetup() {
  await seedE2eFixtures();
}
