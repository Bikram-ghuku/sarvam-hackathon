import { redirect } from "next/navigation";

// A call opens as a panel on the dashboard.
export default async function Page({ params }: PageProps<"/calls/[id]">) {
  const { id } = await params;
  redirect(`/home?call=${encodeURIComponent(id)}`);
}
