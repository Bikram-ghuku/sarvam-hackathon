import { redirect } from "next/navigation";

// Past calls live on the dashboard now.
export default function Page() {
  redirect("/home#calls");
}
