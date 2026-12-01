import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
import { settleFakeApi } from "./fakeApi";

// Unmount, then wait for every fake request to finish, before the next test
// installs its own fetch. Otherwise a late request from this test's screens
// would be logged in the next test's calls.
afterEach(async () => {
  cleanup();
  await settleFakeApi();
});

// jsdom has no media playback. The review screen pauses the video before seeking to a frame.
Object.defineProperty(HTMLMediaElement.prototype, "pause", { configurable: true, value: () => {} });
