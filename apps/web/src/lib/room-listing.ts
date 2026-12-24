import type { components } from "@app/api-client";

import { AUTO_SOURCE } from "./pick-stream";
import type { StreamChoice } from "./watch-target";

/** Where a room's episode list comes from: its own stream, or every source when the host picked
 * a language, since the room then finds the next episode wherever that language is. */
export function roomListing(room: Pick<components["schemas"]["RoomOut"], "source" | "lang" | "language">): StreamChoice {
  return room.language ? { source: AUTO_SOURCE, lang: "sub" } : { source: room.source, lang: room.lang };
}
