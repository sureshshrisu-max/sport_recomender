"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ensureAccount, errorMessage, getToken } from "../../lib/api";

type Team = { id: number; name: string };
const RELATIONS = [
  ["main", "Main club"], ["secondary", "Second club"], ["discovering", "Discovering"],
  ["admired", "Admired"], ["storyline", "Following a story"], ["rival", "Rival"],
] as const;

export default function Clubs() {
  const [teams, setTeams] = useState<Team[] | null>(null);
  const [choices, setChoices] = useState<Record<number, string[]>>({});
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    async function load() {
      const list = await api("/teams");
      if (!list.ok) throw new Error();
      const mine: Record<number, string[]> = {};
      if (getToken()) {
        const saved = await api("/me/clubs");
        if (saved.ok) for (const club of await saved.json()) (mine[club.team_id] ??= []).push(club.relation_type);
      }
      setChoices(mine);
      setTeams(await list.json());
    }
    load().catch(() => setFailed(true));
  }, []);

  function choose(teamId: number, relation: string) {
    setMessage("");
    setChoices((current) => {
      const next = { ...current };
      if (relation === "main") for (const id in next) next[id] = next[id].filter((r) => r !== "main");
      next[teamId] = relation ? [relation] : [];
      return next;
    });
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      await ensureAccount();
      const clubs = Object.entries(choices).flatMap(([id, relations]) => relations.map((relation_type) => ({ team_id: Number(id), relation_type })));
      const response = await api("/me/clubs", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ clubs }) });
      if (!response.ok) throw new Error(await errorMessage(response, "Couldn’t save your clubs."));
      setMessage("Clubs saved.");
    } catch (error) {
      setMessage(error instanceof Error && error.message ? error.message : "Couldn’t save your clubs.");
    } finally {
      setBusy(false);
    }
  }

  if (failed) return <p role="alert" className="text-red-200">Couldn’t load clubs. Check that the backend and database are running.</p>;
  if (!teams) return <p className="text-neutral-400">Loading clubs…</p>;
  if (teams.length === 0) return <p className="text-neutral-400">No clubs yet. They appear after the first data refresh.</p>;
  return <>
    <h1 className="text-3xl font-semibold sm:text-5xl">Your clubs</h1>
    <p className="mt-4 max-w-xl text-neutral-400">Only the clubs you pick here change your ranking. This browser keeps the account; clearing its storage loses it.</p>
    <form onSubmit={save} className="mt-8">
      <div className="grid gap-2 sm:grid-cols-2">
        {teams.map((team) => <label key={team.id} className="flex items-center justify-between gap-3 rounded-lg border border-white/10 px-4 py-3 text-sm">
          <span>{team.name}</span>
          <select value={choices[team.id]?.[0] ?? ""} onChange={(e) => choose(team.id, e.target.value)} className="rounded-lg border border-white/20 bg-[#1b211f] px-2 py-1 text-white">
            <option value="">Not following</option>
            {RELATIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>)}
      </div>
      <button disabled={busy} className="mt-6 rounded-lg bg-lime-300 px-5 py-2.5 text-sm font-semibold text-black">{busy ? "Saving…" : "Save clubs"}</button>
    </form>
    {message && <p role="status" className="mt-3 text-sm text-neutral-300">{message}</p>}
    <Link href="/" className="mt-6 inline-block text-sm text-lime-300">See your matches →</Link>
  </>;
}
