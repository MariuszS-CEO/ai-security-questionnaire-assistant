import { useEffect, useState } from "react";

export type Route =
  | { name: "dashboard" }
  | { name: "documents" }
  | { name: "questionnaires" }
  | { name: "questionnaire"; id: string };

export function parseHash(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (parts[0] === "documents") return { name: "documents" };
  if (parts[0] === "questionnaires" && parts[1]) return { name: "questionnaire", id: parts[1] };
  if (parts[0] === "questionnaires") return { name: "questionnaires" };
  return { name: "dashboard" };
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseHash(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parseHash(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export const navigate = (path: string) => {
  window.location.hash = path;
};
