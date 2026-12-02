export default function AccountGreeting({ register = false }) {
  return (
    <div className="account-greeting">
      <svg className="account-greeting-person" viewBox="0 0 48 48" aria-hidden="true">
        <ellipse cx="22" cy="41" rx="17" ry="4" fill="#c3c9b7" />
        <path d="M7 39c0-9 6-15 15-15s15 6 15 15v3H7z" fill="#91a283" />
        <circle cx="22" cy="18" r="10" fill="#d59a7e" />
        <path d="M12 16c0-8 4-11 10-11s11 4 10 11c-3-4-7-5-10-5s-7 1-10 5z" fill="#59463c" />
        <path className="account-greeting-wave" d="M35 28l6-8" stroke="#d59a7e" strokeWidth="6" strokeLinecap="round" />
      </svg>
      <span>{register ? "Hi there! Create your SurveySense account and help your community be heard." : "Hi there! Welcome back to SurveySense."}</span>
    </div>
  );
}
