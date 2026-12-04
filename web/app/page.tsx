"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Loading } from "@/components/ui";
import { homeFor, useAuth } from "@/lib/auth";

/** "/" just sends people to the right place for their role. */
export default function Home() {
  const { user } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (user === undefined) return;
    router.replace(user ? homeFor(user) : "/login");
  }, [user, router]);
  return <Loading />;
}
