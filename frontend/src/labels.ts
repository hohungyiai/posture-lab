import type { SessionRecord } from "./api";

export const DATE_SOURCE_LABEL: Record<SessionRecord["date_source"], string> = {
  entered: "I know the date",
  file_metadata: "Taken from the video file",
  unknown: "Unknown",
};

export const AIM_LABEL: Record<SessionRecord["stated_aim"], string> = {
  basic: "Basic",
  enhanced: "Enhanced",
  research: "Research",
};
