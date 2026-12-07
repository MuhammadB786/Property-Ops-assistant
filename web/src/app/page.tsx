"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

// The home page just sends you to search (or to login, from there).
export default function Home() {
  const router = useRouter();
  useEffect(() => router.replace("/search/"), [router]);
  return null;
}
