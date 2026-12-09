import Ust from "../components/Ust";
import DurumPaneli from "../components/DurumPaneli";

export const dynamic = "force-dynamic";

export default function Durum() {
  return (
    <div className="sayfa">
      <Ust aktif="/" baslik="Bot Durumu" alt="Canlı durum, karakterler ve uzaktan kontrol. Bilgisayardaki ajan (gozetim/uzak.py) üzerinden." />
      <DurumPaneli />
    </div>
  );
}
