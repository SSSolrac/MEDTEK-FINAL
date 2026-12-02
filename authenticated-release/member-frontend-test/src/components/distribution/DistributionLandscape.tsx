import { useId } from "react";
import { Package, Truck, Warehouse } from "lucide-react";
import { philippinesOutline } from "../auth/philippines-outline";

export function DistributionLandscape() {
  const dotsId = useId();

  return (
    <div className="distribution-landscape" aria-hidden="true">
      <svg viewBox="0 0 1000 248" focusable="false">
        <defs>
          <pattern
            id={dotsId}
            width="9"
            height="9"
            patternUnits="userSpaceOnUse"
          >
            <circle cx="4.5" cy="4.5" r="1.95" fill="currentColor" />
          </pattern>
        </defs>
        <path
          className="distribution-landscape-map"
          d={philippinesOutline}
          transform="translate(420 9) scale(.39)"
          fill={`url(#${dotsId})`}
        />
        {/* Abstract curves stay clear of the map and carry no route data. */}
        <g className="distribution-landscape-routes">
          <path d="M34 186C126 186 163 81 264 81C323 81 355 111 408 111" />
          <path d="M98 211C180 211 223 137 294 137C333 137 357 151 403 151" />
          <path d="M603 120C662 120 705 162 761 162C848 162 884 76 965 76" />
          <path d="M611 169C663 169 693 200 749 200C816 200 858 148 908 148" />
          <path
            className="distribution-landscape-gold"
            d="M122 157C145 141 166 122 189 105M808 151C829 140 847 125 866 112"
          />
          <circle cx="34" cy="186" r="3" />
          <circle cx="264" cy="81" r="3" />
          <circle cx="294" cy="137" r="2.5" />
          <circle cx="403" cy="151" r="2.5" />
          <circle cx="603" cy="120" r="2.5" />
          <circle cx="761" cy="162" r="3" />
          <circle cx="908" cy="148" r="2.5" />
          <circle
            className="distribution-landscape-gold"
            cx="965"
            cy="76"
            r="3"
          />
        </g>
        <g className="distribution-landscape-symbols">
          <Package x={127} y={84} size={26} strokeWidth={1.25} />
          <Warehouse x={316} y={44} size={32} strokeWidth={1.15} />
          <Truck x={799} y={69} size={30} strokeWidth={1.2} />
        </g>
      </svg>
    </div>
  );
}
