// The Quorvid mark: viewfinder corner brackets around a play mark.
export default function Logo({ size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M3,7.5 L3,3 L7.5,3" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M16.5,3 L21,3 L21,7.5" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M3,16.5 L3,21 L7.5,21" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M16.5,21 L21,21 L21,16.5" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <polygon points="9.5,8.3 9.5,15.7 16.7,12" fill="#fff" />
    </svg>
  );
}
