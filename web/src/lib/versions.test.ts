import { test } from "node:test";
import assert from "node:assert/strict";
import { groupVersions } from "./versions.ts";

const d = (id: string, title: string, version: number, is_current: boolean, property_id: string | null = null) => ({ id, title, version, is_current, property_id });

test("a retired version goes under the current one", () => {
  const groups = groupVersions([d("v2", "Rent and late fee policy", 2, true), d("v1", "Rent and late fee policy", 1, false)]);
  assert.equal(groups.length, 1);
  assert.equal(groups[0].current.id, "v2");
  assert.deepEqual(groups[0].older.map((x) => x.id), ["v1"]);
});

test("the same title in two properties stays two documents", () => {
  const groups = groupVersions([d("a", "Parking rules", 1, true, "p1"), d("b", "parking rules", 1, true, "p2")]);
  assert.equal(groups.length, 2);
});

test("group order follows the first appearance", () => {
  const groups = groupVersions([d("x", "B doc", 1, true), d("y", "A doc", 1, true)]);
  assert.deepEqual(groups.map((g) => g.current.id), ["x", "y"]);
});

test("with only old versions, the highest version leads", () => {
  const groups = groupVersions([d("o1", "Old", 1, false), d("o2", "Old", 2, false)]);
  assert.equal(groups[0].current.id, "o2");
});
