/** Readable label for an IANA time zone id, for example "Europe/Amsterdam (UTC+01:00, Central European Standard Time)". */
export function describeTimezone(id: string, at: Date = new Date()): string {
  try {
    const part = (style: "longOffset" | "long") =>
      new Intl.DateTimeFormat("en-US", { timeZone: id, timeZoneName: style })
        .formatToParts(at)
        .find((p) => p.type === "timeZoneName")?.value;
    const offset = (part("longOffset") ?? "").replace("GMT", "UTC") || "UTC";
    const name = part("long");
    const shownOffset = offset === "UTC" ? "UTC+00:00" : offset;
    return name ? `${id.replace(/_/g, " ")} (${shownOffset}, ${name})` : `${id.replace(/_/g, " ")} (${shownOffset})`;
  } catch {
    return id;
  }
}
