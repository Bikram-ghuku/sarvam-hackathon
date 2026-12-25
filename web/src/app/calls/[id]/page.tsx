import { Suspense } from "react";
import { redirect } from "next/navigation";

// A call opens as a panel on the dashboard.
export default function Page({ params }: PageProps<"/calls/[id]">) {
  return (
    <Suspense fallback={null}>
      <Go params={params} />
    </Suspense>
  );
}

async function Go({ params }: { params: PageProps<"/calls/[id]">["params"] }): Promise<never> {
  const { id } = await params;
  redirect(`/home?call=${encodeURIComponent(id)}`);
}
