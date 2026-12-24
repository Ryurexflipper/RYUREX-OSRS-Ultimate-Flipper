export type MemberRole = { name: string; colour: string; position: number };

export type ActiveMember = { displayName: string; role?: MemberRole | null };

const HEX_COLOUR = /^#[0-9a-fA-F]{6}$/;

/** A role colour that is safe to put in a style attribute, or undefined (then the normal text colour is used). */
export function roleColour(role?: MemberRole | null): string | undefined {
  const colour = role?.colour ?? "";
  return HEX_COLOUR.test(colour) ? colour : undefined;
}

/** Highest role first, then by name. Members without a role sort last. */
export function sortMembers<T extends ActiveMember>(members: T[]): T[] {
  return [...members].sort((a, b) => {
    const byRole = (b.role?.position ?? 0) - (a.role?.position ?? 0);
    return byRole !== 0 ? byRole : a.displayName.localeCompare(b.displayName, undefined, { sensitivity: "base" });
  });
}
