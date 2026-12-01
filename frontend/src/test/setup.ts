import "@testing-library/jest-dom/vitest";

// jsdom has no media playback. The review screen pauses the video before seeking to a frame.
Object.defineProperty(HTMLMediaElement.prototype, "pause", { configurable: true, value: () => {} });
