import { useId } from "react";
import { philippinesOutline } from "./philippines-outline";

// Hub names checked against the installation's saved hub_map.csv (MANILA, CEBU,
// CDO, DAVAO). City coordinates: https://www.geonames.org/PH/largest-cities-in-philippines.html
// These locate modeled cities, not specific facilities or transport routes.
const hubs = [
  {
    name: "Manila",
    latitude: 14.6042,
    longitude: 120.9822,
    labelX: 121,
    labelY: 243,
    anchor: "end",
    leader: "153.38,246.87 134,246.87",
  },
  {
    name: "Cebu",
    latitude: 10.31672,
    longitude: 123.89071,
    labelX: 303,
    labelY: 392,
    anchor: "start",
    leader: "255.17,400.36 283,400.36 293,392",
  },
  {
    name: "Cagayan de Oro",
    latitude: 8.48222,
    longitude: 124.64722,
    labelX: 254,
    labelY: 455,
    anchor: "end",
    leader: "281.65,466.04 271,455 264,455",
  },
  {
    name: "Davao",
    latitude: 7.07306,
    longitude: 125.61278,
    labelX: 356,
    labelY: 542,
    anchor: "start",
    leader: "315.45,516.48 336,542 346,542",
  },
] as const;

export default function AuthHubMap() {
  const id = useId();
  const clipId = `${id}-islands`;
  const dotsId = `${id}-dots`;
  return (
    <figure className="auth-hub-map">
      <svg
        viewBox="4 16 414 582"
        role="img"
        aria-labelledby={`${id}-title ${id}-description`}
      >
        <title id={`${id}-title`}>Philippines modeled hubs</title>
        <desc id={`${id}-description`}>
          Dotted map of the Philippines marking Manila, Cebu, Cagayan de Oro,
          and Davao at city-level locations.
        </desc>
        <defs>
          <clipPath id={clipId}>
            <path d={philippinesOutline} />
          </clipPath>
          <pattern
            id={dotsId}
            width="5.5"
            height="5.5"
            patternUnits="userSpaceOnUse"
          >
            <circle cx="2.75" cy="2.75" r="1.05" fill="#91a5c1" />
          </pattern>
        </defs>
        <path
          d={philippinesOutline}
          fill="none"
          stroke="#91a5c1"
          strokeWidth="0.45"
          opacity="0.35"
        />
        <g clipPath={`url(#${clipId})`}>
          <rect width="460" height="640" fill={`url(#${dotsId})`} />
        </g>
        {hubs.map((hub) => (
          <g key={hub.name} className="auth-map-hub">
            <polyline points={hub.leader} />
            <circle
              cx={(hub.longitude - 116.6) * 35}
              cy={(21.5 - hub.latitude) * 35.8}
              r="5"
            />
            <text
              x={hub.labelX}
              y={hub.labelY}
              textAnchor={hub.anchor}
              dominantBaseline="middle"
            >
              {hub.name}
            </text>
          </g>
        ))}
      </svg>
    </figure>
  );
}
