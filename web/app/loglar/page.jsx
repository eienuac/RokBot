import Ust from "../../components/Ust";
import LogPaneli from "../../components/LogPaneli";

export const dynamic = "force-dynamic";

export default function Loglar() {
  return (
    <div className="sayfa">
      <Ust aktif="/loglar" baslik="Loglar ve Sorunlar" alt="Botun son log satırları ve bekçinin yakaladığı sorunlar." />
      <LogPaneli />
    </div>
  );
}
