import "server-only";

import { cache } from "react";

import { isUnit, type MappingResult, type ProvisionNode } from "@/lib/law";

import { keepSlashes } from "./paths";
import { serverApi } from "./server";

/** Reads from the API, once per request however many components ask. */

function required<T>(data: T | undefined, what: string): T {
  if (data === undefined) throw new Error(`The API did not return ${what}.`);
  return data;
}

export const getStats = cache(async () => {
  const { data } = await (await serverApi()).GET("/api/v1/stats");
  return required(data, "its statistics");
});

export const getActs = cache(async () => {
  const { data } = await (await serverApi()).GET("/api/v1/acts");
  return required(data, "its list of Acts");
});

/** Null when there is no such Act. */
export const getAct = cache(async (id: string) => {
  const api = await serverApi();
  const { data, response } = await api.GET("/api/v1/acts/{act_id}", {
    params: { path: { act_id: id } },
  });
  return response.status === 404 ? null : required(data, id);
});

/** The whole section around a provision, or null when there is no such provision. */
export const getProvision = cache(async (id: string) => {
  const api = await serverApi();
  const { data, response } = await api.GET("/api/v1/provisions/{provision_id}", {
    params: { path: { provision_id: id } },
    pathSerializer: keepSlashes,
  });
  return response.status === 404 ? null : required(data, id);
});

/** Null when the API will not take the query because of its length. */
export async function searchActs(query: string) {
  const api = await serverApi();
  const { data, response } = await api.GET("/api/v1/search", { params: { query: { q: query } } });
  return response.status === 422 ? null : required(data, "search results").hits;
}

/** Old and new counterparts of a section, including those of its sub-sections. */
export async function getMappings(node: ProvisionNode): Promise<MappingResult[]> {
  if (!isUnit(node.kind)) return [];
  const api = await serverApi();
  const { data } = await api.GET("/api/v1/mappings", {
    params: { query: { provision_id: node.id } },
  });
  return required(data, `the mappings of ${node.id}`);
}
