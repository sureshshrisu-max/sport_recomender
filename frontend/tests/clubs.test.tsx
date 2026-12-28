import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import Clubs from "../app/clubs/page";
import Discover from "../app/page";

const reply = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body });

beforeEach(() => window.localStorage.clear());
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("Clubs", () => {
  it("creates an account on first save and sends the chosen club with its token", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url === "/api/teams") return reply([{ id: 3, name: "Fixture Town" }]);
      if (url === "/api/users") return reply({ id: 1, token: "t0ken" }, 201);
      return reply([]);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<Clubs />);
    fireEvent.change(await screen.findByRole("combobox"), { target: { value: "main" } });
    fireEvent.click(screen.getByRole("button", { name: "Save clubs" }));
    expect(await screen.findByText("Clubs saved.")).toBeTruthy();
    const [, init] = fetchMock.mock.calls.at(-1) as unknown as [string, RequestInit];
    expect(init.headers).toMatchObject({ Authorization: "Bearer t0ken" });
    expect(JSON.parse(init.body as string)).toEqual({ clubs: [{ team_id: 3, relation_type: "main" }] });
  });

  it("shows the server's rate-limit message when sign-up is throttled", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url === "/api/teams") return reply([{ id: 3, name: "Fixture Town" }]);
      if (url === "/api/users") return reply({ detail: "Too many requests. Please try again later." }, 429);
      return reply([]);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<Clubs />);
    fireEvent.change(await screen.findByRole("combobox"), { target: { value: "main" } });
    fireEvent.click(screen.getByRole("button", { name: "Save clubs" }));
    expect(await screen.findByText("Too many requests. Please try again later.")).toBeTruthy();
  });
});

describe("personal ranking", () => {
  it("shows why a followed club moved a match up", async () => {
    window.localStorage.setItem("fanforge.token", "t0ken");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply([{ id: 1, home_team: { name: "A" }, away_team: { name: "B" }, kickoff_at: "2027-01-01T15:00:00Z", coolness: 60, why_watch: [], personal_score: 90, personal_reasons: ["A is your main club."] }])));
    render(<Discover />);
    expect(await screen.findByText(/A is your main club/)).toBeTruthy();
    expect(screen.getByText("Ranked for your clubs")).toBeTruthy();
  });

  it("drops a token the server rejects and retries without it", async () => {
    window.localStorage.setItem("fanforge.token", "stale");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(reply({}, 401)).mockResolvedValueOnce(reply([])));
    render(<Discover />);
    expect(await screen.findByText(/No scored upcoming matches/)).toBeTruthy();
    expect(window.localStorage.getItem("fanforge.token")).toBeNull();
  });
});
