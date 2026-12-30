import { expect, test } from "@playwright/test";
import { scoreDifference } from "../src/utils/sensitivity";

test("sensitivity differences preserve direction and reject invalid scores", () => {
  expect(scoreDifference(70, 73)).toBe(3);
  expect(scoreDifference(73, 70)).toBe(-3);
  expect(scoreDifference(70, 70)).toBe(0);
  expect(scoreDifference(NaN, 70)).toBeNull();
  expect(scoreDifference(70, 101)).toBeNull();
});
