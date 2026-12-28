import { useEffect, useState } from "react";
import {
  ArrowClockwiseIcon, CheckCircleIcon, DeviceMobileIcon, EyeglassesIcon,
  MapPinIcon, PencilSimpleIcon, ScanIcon, XIcon,
} from "@phosphor-icons/react";
import { QRCodeSVG } from "qrcode.react";
import "./account.css";

function EditName({ name, onSave, onCancel }) {
  const [draft, setDraft] = useState(name);
  const value = draft.trim();
  const length = Array.from(value).length;
  const valid = length >= 1 && length <= 12;

  return (
    <form onSubmit={event => {
      event.preventDefault();
      if (valid) onSave(value);
    }}>
      <label className="account-label" htmlFor="account-name">修改昵称</label>
      <input id="account-name" autoFocus autoComplete="off" value={draft}
        onChange={event => setDraft(event.target.value)}
        aria-invalid={!valid} aria-describedby="account-limit" />
      <p id="account-limit" aria-live="polite">请输入 1–12 个字 · {length}/12</p>
      <button className="account-primary" disabled={!valid}>保存昵称</button>
      <button type="button" className="account-secondary" onClick={onCancel}>取消</button>
    </form>
  );
}

const lifetime = 120;

function Pairing({ onConfirm, onCancel }) {
  const [deadline, setDeadline] = useState(() => Date.now() + lifetime * 1000);
  const [seconds, setSeconds] = useState(lifetime);
  const [code, setCode] = useState("");

  useEffect(() => {
    const timer = setInterval(() => {
      const left = Math.ceil((deadline - Date.now()) / 1000);
      setSeconds(Math.max(0, left));
      if (left <= 0) clearInterval(timer);
    }, 1000);
    return () => clearInterval(timer);
  }, [deadline]);

  function refresh() {
    setDeadline(Date.now() + lifetime * 1000);
    setSeconds(lifetime);
    setCode("");
  }

  function advance() {
    // Recheck in case the browser throttled the timer in a background tab.
    if (Date.now() >= deadline) return setSeconds(0);
    if (code) return onConfirm();
    setCode(String(Math.floor(Math.random() * 900000) + 100000));
  }

  if (!seconds) return (
    <>
      <h2 role="status">绑定码已过期</h2>
      <p>刷新后，请重新模拟眼镜扫码。</p>
      <button className="account-primary" onClick={refresh}>
        <ArrowClockwiseIcon size={19} />刷新绑定码
      </button>
      <button className="account-secondary" onClick={onCancel}>取消绑定</button>
    </>
  );

  return (
    <>
      <h2 aria-live="polite">{code ? "核对两端的六位数字" : "绑定 Rokid 眼镜"}</h2>
      {code ? (
        <div className="account-codes">
          <div><span><EyeglassesIcon size={19} />眼镜端</span><strong>{code}</strong></div>
          <div><span><DeviceMobileIcon size={17} />小程序端</span><strong>{code}</strong></div>
        </div>
      ) : (
        <QRCodeSVG className="account-qr" value={`LOCAL-DEMO-ONLY:${deadline}`}
          title="小程序模拟绑定码" size={156} marginSize={4} fgColor="#10182b" />
      )}
      <p className="account-expiry" role="timer">{seconds} 秒后失效</p>
      <button className="account-primary" onClick={advance}>
        {code ? "数字一致，确认绑定" : <><ScanIcon size={20} weight="bold" />模拟眼镜扫码</>}
      </button>
      <button className="account-secondary" onClick={code ? refresh : onCancel}>
        {code ? "取消，重新扫码" : "取消绑定"}
      </button>
    </>
  );
}

export function Account({ profile, onName, onBound, onClose, place }) {
  const [mode, setMode] = useState("overview");
  const overview = () => setMode("overview");

  function finish(bound) {
    onBound(bound);
    onClose();
  }

  return (
    <section className="account-sheet">
      <img className="account-cover" src="/art/coast.png" alt="" />
      <button className="account-close" aria-label="关闭小程序" onClick={onClose}>
        <XIcon size={18} weight="bold" />
      </button>
      <header className="account-player">
        <img src="/art/traveler.webp" alt="" width="50" height="50" />
        <div>
          <strong>{profile.name}</strong>
          <span><MapPinIcon size={15} />{place}</span>
        </div>
        {mode === "overview" && (
          <button className="account-edit" aria-label="修改昵称" onClick={() => setMode("edit")}>
            <PencilSimpleIcon size={19} />
          </button>
        )}
      </header>
      <div className="account-body">
        {mode === "edit" ? (
          <EditName name={profile.name} onSave={value => { onName(value); overview(); }}
            onCancel={overview} />
        ) : mode === "unlink" ? (
          <>
            <h2>解除眼镜绑定？</h2>
            <p>本机保留角色和进度，重新绑定后可继续冒险。</p>
            <button className="account-primary account-danger" onClick={() => finish(false)}>
              确认解绑
            </button>
            <button className="account-secondary" onClick={overview}>取消</button>
          </>
        ) : profile.bound ? (
          <>
            <div className="account-device">
              <EyeglassesIcon size={26} /><strong>Rokid AI Glasses</strong>
              <span><CheckCircleIcon size={16} weight="fill" />已绑定</span>
            </div>
            <button className="account-primary" onClick={onClose}>返回游戏</button>
            <button className="account-secondary" onClick={() => setMode("unlink")}>
              解除绑定
            </button>
          </>
        ) : (
          <Pairing onConfirm={() => finish(true)} onCancel={onClose} />
        )}
      </div>
      <footer>小程序模拟 · 仅保存在本机</footer>
    </section>
  );
}
