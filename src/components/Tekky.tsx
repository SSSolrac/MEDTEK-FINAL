/** Proposed MedTek design character; decorative presentation only. */
export function Tekky({ className = "" }: { className?: string }) {
  return (
    <svg
      className={`tekky ${className}`}
      viewBox="0 0 220 280"
      fill="none"
      aria-hidden="true"
    >
      <ellipse cx="111" cy="266" rx="66" ry="7" fill="#26375D" opacity=".12" />
      <path d="M71 244 57 264h30l-2-22m49 0 2 22h28l-17-23" fill="#E7A71B" />
      <path
        d="M49 150C17 143 15 115 21 103c16 11 28 23 37 40m113 10c32 6 35 24 26 36-17-4-26-19-31-28"
        fill="#E3BF2A"
      />
      <path
        d="M52 152c17-12 100-12 117 0l-6 61c-5 33-27 46-55 46s-49-16-54-48z"
        fill="white"
        stroke="#D9DDE7"
        strokeWidth="4"
      />
      <path
        d="m88 149 21 25 22-25 6 24-28 78-27-78z"
        fill="#FAFBFD"
        stroke="#D9DDE7"
        strokeWidth="4"
      />
      <path d="m96 151 13 23 16-23" fill="#26375D" />
      <path d="M148 177v25h-17v-25" stroke="#D9DDE7" strokeWidth="4" />
      <path
        d="M137 171v17"
        stroke="#26375D"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M145 174v14"
        stroke="#E3BF2A"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <circle cx="74" cy="205" r="10" fill="#26375D" />
      <path
        d="m70 202 5 7 3-9"
        stroke="white"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="m91 28-4-19c12 2 16 9 18 19m8-1 8-23c6 7 4 15 0 24m8 3 16-16c1 10-3 16-9 23"
        fill="#CFAC24"
      />
      <circle cx="110" cy="94" r="76" fill="#E8C839" />
      <path d="M39 91a72 72 0 0 1 139-21c-27-28-89-29-139 21" fill="#F6DE77" />
      <ellipse cx="110" cy="109" rx="55" ry="51" fill="#FFF7D5" />
      <path
        d="M62 76q47-34 97 0"
        stroke="#FFF0A3"
        strokeWidth="9"
        strokeLinecap="round"
      />
      <ellipse cx="83" cy="101" rx="15" ry="21" fill="#26375D" />
      <ellipse cx="138" cy="101" rx="15" ry="21" fill="#26375D" />
      <circle cx="88" cy="91" r="6" fill="white" />
      <circle cx="143" cy="91" r="6" fill="white" />
      <circle cx="79" cy="109" r="3" fill="white" />
      <circle cx="134" cy="109" r="3" fill="white" />
      <ellipse cx="66" cy="122" rx="11" ry="7" fill="#F5AE96" opacity=".7" />
      <ellipse cx="156" cy="122" rx="11" ry="7" fill="#F5AE96" opacity=".7" />
      <path d="m99 120 12 20 12-20q-12-9-24 0" fill="#F2A514" />
      <path
        d="m103 145q8 7 17-1"
        stroke="#C78B12"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx="110" cy="47" r="16" fill="white" />
      <circle cx="110" cy="47" r="11" fill="#26375D" />
      <circle cx="110" cy="47" r="6" stroke="white" strokeWidth="2" />
      <circle cx="108" cy="44" r="2" fill="white" />
    </svg>
  );
}
