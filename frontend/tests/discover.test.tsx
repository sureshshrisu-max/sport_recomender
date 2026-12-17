import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import Discover from "../app/page";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
describe("Discover", () => {
  it("shows the honest empty state for an empty response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ok:true,json:async()=>[]}));
    render(<Discover />);
    expect(await screen.findByText(/No scored upcoming matches/)).toBeTruthy();
  });
  it("reports backend errors instead of inventing matches", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ok:false}));
    render(<Discover />);
    expect(await screen.findByRole("alert")).toBeTruthy();
  });
});
