/** Treiber-Katalog vom Server, Texte in der eingestellten Sprache. */
import { st } from "../i18n/server";
import { get } from "./api";
import type { DriverMeta } from "./types";

export async function loadDrivers(category?: string): Promise<DriverMeta[]> {
  const list = await get<DriverMeta[]>(category ? `/api/drivers?category=${category}` : "/api/drivers");
  return list.map((d) => ({
    ...d, name: st(d.name), description: st(d.description), notes: d.notes && st(d.notes),
    fields: d.fields.map((f) => ({
      ...f, label: st(f.label), help: f.help && st(f.help), placeholder: f.placeholder && st(f.placeholder),
      options: f.options?.map((o) => ({ ...o, label: st(o.label) })) ?? f.options,
    })),
    setup: d.setup?.map((s) => ({ ...s, text: st(s.text), link_label: s.link_label && st(s.link_label) })),
  }));
}
