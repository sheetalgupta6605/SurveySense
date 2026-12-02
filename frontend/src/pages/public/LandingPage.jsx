import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, MapPin, X } from "lucide-react";
import LoginPage from "./LoginPage";
import RegisterPage from "./RegisterPage";
import VillageCanvas from "../../components/VillageCanvas";
import "./LandingPage.css";

export default function LandingPage() {
  const [accountPanel, setAccountPanel] = useState(null);
  const [isClosing, setIsClosing] = useState(false);
  const [visits, setVisits] = useState(0);
  const handleVisit = useCallback((count) => setVisits(count), []);
  const stats = [
    { label: "Households visited", value: 143 + visits, note: "Community outreach" },
    { label: "Responses collected", value: 111 + visits, note: "Voices heard" },
    { label: "Survey progress", value: `${Math.min(100, 90 + visits)}%`, note: "Currently active" },
  ];
  const panelRef = useRef(null);
  const openerRef = useRef(null);
  const closeTimerRef = useRef(null);


  const openAccount = (event, panel) => {
    event.preventDefault();
    if (closeTimerRef.current) {
      clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
    setIsClosing(false);
    openerRef.current = event.currentTarget;
    setAccountPanel(panel);
  };

  const closeAccount = () => {
    const prefersReducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (prefersReducedMotion) {
      setIsClosing(false);
      setAccountPanel(null);
      openerRef.current?.focus();
      return;
    }
    if (isClosing || !accountPanel) return;
    setIsClosing(true);
    closeTimerRef.current = setTimeout(() => {
      setAccountPanel(null);
      setIsClosing(false);
      closeTimerRef.current = null;
      openerRef.current?.focus();
    }, 260);
  };

  useEffect(() => () => {
    if (closeTimerRef.current) clearTimeout(closeTimerRef.current);
  }, []);

  useEffect(() => {
    if (!accountPanel || isClosing) return undefined;
    panelRef.current?.querySelector("input")?.focus();
    const onKeyDown = (event) => {
      if (event.key === "Escape") closeAccount();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [accountPanel, isClosing]);

  return (
    <main className={`landing ${accountPanel ? "has-account" : ""}`}>
      <div className="landing-scene" aria-hidden="true">
        <VillageCanvas onVisit={handleVisit} />
      </div>
      <div className="landing-wash" aria-hidden="true" />
      <div className="landing-inner">
        <header className="landing-header">
          <Link className="landing-logo" to="/" aria-label="SurveySense home">
            <img className="landing-logo-pin" src="/icons/surveysense-pin.svg" alt="" />
            Survey<span>Sense.</span>
          </Link>
          <nav className="landing-nav" aria-label="Account navigation">
            <Link to="/login" className="landing-login" onClick={(e) => openAccount(e, "login")}>Login <ArrowRight size={15} aria-hidden="true" /></Link>
            <Link to="/register" className="landing-register" onClick={(e) => openAccount(e, "register")}>Get Started <ArrowRight size={15} aria-hidden="true" /></Link>
          </nav>
        </header>

        <section className="landing-hero" aria-labelledby="landing-title">
          <div className="landing-copy">
            <div className="landing-eyebrow"><span>✦</span> SMART SURVEY MANAGEMENT</div>
            <h1 id="landing-title">Real People.<br />Real Voices.<br /><em>Better Decisions.</em></h1>
            <p className="landing-description">
             
Bridging the gap between questions and answers through a smarter approach to data collection. Organize surveys, capture diverse perspectives, and discover insights that inspire meaningful progress.
              </p>

            <div className="landing-activity">
              <div className="landing-activity-heading">
                <strong>Community Survey in Action</strong>
                <span className="landing-live"><span /> LIVE ACTIVITY</span>
              </div>
              <div className="landing-activity-details">
                <span><MapPin size={14} aria-hidden="true" /> Community Zone 01</span>
                <span>Visiting households across the community...</span>
              </div>
            </div>
          </div>
          {accountPanel && (
            <section
              className={`landing-account-panel ${accountPanel === "register" ? "is-register" : ""} ${isClosing ? "is-closing" : ""}`}
              ref={panelRef}
              aria-label={accountPanel === "login" ? "Login" : "Surveyor registration"}
            >
              <button type="button" className="landing-account-close" onClick={closeAccount} aria-label="Close account panel"><X size={17} /></button>
              {accountPanel === "login" ? <LoginPage onSwitch={setAccountPanel} onClose={closeAccount} /> : <RegisterPage onSwitch={setAccountPanel} />}
            </section>
          )}
        </section>

        <section className="landing-stats" aria-label="Illustrative survey activity">
          {stats.map((stat) => <div className="landing-stat" key={stat.label}>
            <span>{stat.label}</span><strong>{stat.value}</strong><small><span aria-hidden="true">●</span> {stat.note}</small>
          </div>)}
        </section>
        <footer className="landing-footer">SurveySense · Connecting communities through data · Illustrative activity</footer>
      </div>
    </main>
  );
}
