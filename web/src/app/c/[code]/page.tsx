import { Suspense } from "react";
import { CallScreen } from "./call-screen";

export default function Page() {
  return (
    <div className="flex min-h-screen flex-col bg-night text-chalk">
      <Suspense fallback={null}>
        <CallScreen />
      </Suspense>
    </div>
  );
}
