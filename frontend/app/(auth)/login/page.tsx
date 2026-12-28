import type { Metadata } from "next";
import { LoginForm } from "./form";
export const metadata: Metadata = { title: "Sign in" };
export default async function Page({ searchParams }: PageProps<"/login">) {
  const { next } = await searchParams;
  return <LoginForm next={typeof next === "string" ? next : null} />;
}
