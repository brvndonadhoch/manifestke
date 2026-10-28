import { describe, expect, it } from "vitest";
import { ApiError, fieldErrors, formError } from "./api";
import { isoToZonedLocal, zonedLocalToIso } from "./tz";
import { slugify } from "./utils";

describe("time zones", () => {
  it("converts wall-clock time in the event zone to UTC", () => {
    expect(zonedLocalToIso("2026-12-01T18:00", "Africa/Nairobi")).toBe("2026-12-01T15:00:00.000Z");
    expect(zonedLocalToIso("2026-12-01T18:00", "Europe/London")).toBe("2026-12-01T18:00:00.000Z");
    expect(zonedLocalToIso("2026-07-01T18:00", "Europe/London")).toBe("2026-07-01T17:00:00.000Z");
    expect(zonedLocalToIso("2026-03-08T12:00", "America/New_York")).toBe("2026-03-08T16:00:00.000Z");
  });
  it("round-trips", () => {
    const iso = "2026-12-01T15:00:00.000Z";
    expect(isoToZonedLocal(iso, "Africa/Nairobi")).toBe("2026-12-01T18:00");
    expect(zonedLocalToIso(isoToZonedLocal(iso, "Asia/Tokyo"), "Asia/Tokyo")).toBe(iso);
  });
});

describe("slugify", () => {
  it("makes url-safe slugs", () => {
    expect(slugify("Nairobi Tech Summit 2026!")).toBe("nairobi-tech-summit-2026");
    expect(slugify("  Café  Night ")).toBe("cafe-night");
  });
});

describe("error helpers", () => {
  it("extracts the first message per field", () => {
    const err = new ApiError(400, { name: ["Required."], slug: ["Taken.", "x"] });
    expect(fieldErrors(err)).toEqual({ name: "Required.", slug: "Taken." });
    expect(formError(err)).toBeNull();
  });
  it("surfaces detail messages", () => {
    expect(formError(new ApiError(409, { detail: "Has registrations." }))).toBe("Has registrations.");
  });
});
