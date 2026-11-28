import * as React from "react"

interface LogoProps extends React.SVGProps<SVGSVGElement> {
  size?: number
}

export function Logo({ size = 24, className, ...props }: LogoProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      shapeRendering="crispEdges"
      aria-hidden="true"
      {...props}
    >
      <path d="M7 3H21L27 9V28H7V3Z" fill="currentColor" fillOpacity="0.16" stroke="currentColor" strokeWidth="2.5" />
      <path d="M20 3V10H27" stroke="currentColor" strokeWidth="2.5" />
      <path d="M17 11V20M13 16L17 20L21 16M11 24H23" stroke="currentColor" strokeWidth="2.5" strokeLinecap="square" strokeLinejoin="miter" />
    </svg>
  )
}
