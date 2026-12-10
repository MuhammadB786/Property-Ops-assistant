"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

// The home page just sends you to search (or to login, from there).
// A demo link (/?demo=admin) goes to the login page, which signs in for you.
export default function Home() {
  const router = useRouter();
  useEffect(() => {
    const demo = new URLSearchParams(window.location.search).get("demo");
    router.replace(demo ? `/login/?demo=${encodeURIComponent(demo)}` : "/search/");
  }, [router]);
  return null;
}
