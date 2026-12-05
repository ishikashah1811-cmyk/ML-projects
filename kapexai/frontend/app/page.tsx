import { LangProvider } from "@/components/LangProvider";
import { Planner } from "@/components/Planner";

export default function Home() {
  return (
    <LangProvider>
      <Planner />
    </LangProvider>
  );
}
