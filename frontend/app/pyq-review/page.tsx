"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function PyqReviewPage() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/pyq-library");
  }, [router]);
  return <main className="auth-loading">PYQ classification and quality checks run automatically. Redirecting to the PYQ library…</main>;
}
