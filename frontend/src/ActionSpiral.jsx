import { useRef } from "react";
import {
  motion,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";
import {
  Calculator,
  Code,
  Database,
  Flame,
  Globe,
  Hammer,
  Leaf,
  Lightbulb,
  Orbit,
  Repeat,
  Sprout,
  Wrench,
  Zap,
} from "lucide-react";

// Every question here gets a real answer from OpenDoor's notes (checked
// against /api/quick-answer), so tapping any door shows something worth
// seeing.
export const SPIRAL_DOORS = [
  {
    title: "Photosynthesis",
    question: "what is photosynthesis",
    tag: "Biology",
    icon: Leaf,
  },
  {
    title: "Gravity",
    question: "what is gravity",
    tag: "Physics",
    icon: Orbit,
  },
  {
    title: "Ohm's law",
    question: "what is Ohm's law",
    tag: "Electricity",
    icon: Zap,
  },
  {
    title: "Thermodynamics",
    question: "what is the first law of thermodynamics",
    tag: "Physics",
    icon: Flame,
  },
  {
    title: "Spaced repetition",
    question: "what is spaced repetition",
    tag: "Study skills",
    icon: Repeat,
  },
  {
    title: "Feynman technique",
    question: "what is the Feynman technique",
    tag: "Study skills",
    icon: Lightbulb,
  },
  {
    title: "Growth mindset",
    question: "what is a growth mindset",
    tag: "Mindset",
    icon: Sprout,
  },
  { title: "DNS", question: "what is DNS", tag: "Networking", icon: Globe },
  {
    title: "Python lists",
    question: "what is a Python list",
    tag: "Coding",
    icon: Code,
  },
  {
    title: "SQL JOIN",
    question: "what is a SQL JOIN",
    tag: "Databases",
    icon: Database,
  },
  {
    title: "P-trap",
    question: "what is a P-trap",
    tag: "Plumbing",
    icon: Wrench,
  },
  {
    title: "Plumbing career",
    question: "how do I start a plumbing career",
    tag: "Trades",
    icon: Hammer,
  },
  {
    title: "Quick math",
    question: "what is 12*7",
    tag: "Math",
    icon: Calculator,
  },
];

const STEP_DEGREES = 360 / 9; // nine doors per full turn of the spiral

// The action spiral: doors arranged on a 3D helix that turns and climbs as
// the page scrolls. Only the helix itself moves (one transform per frame),
// so it stays smooth on phones. People who ask for reduced motion get the
// same doors as a plain list instead.
export default function ActionSpiral({ onPick }) {
  const reduceMotion = useReducedMotion();
  const trackRef = useRef(null);
  const { scrollYProgress } = useScroll({
    target: trackRef,
    offset: ["start start", "end end"],
  });
  const progress = useSpring(scrollYProgress, {
    stiffness: 120,
    damping: 24,
    mass: 0.4,
  });
  const turns = SPIRAL_DOORS.length / 9;
  const rotateY = useTransform(progress, [0, 1], [18, 18 - 360 * turns]);
  const climb = useTransform(progress, [0, 1], ["0%", "-100%"]);

  const list = (
    <ul className="spiral-list" aria-label="Topics OpenDoor can answer">
      {SPIRAL_DOORS.map((door) => {
        const Icon = door.icon;
        return (
          <li key={door.title}>
            <button className="spiral-chip" onClick={() => onPick(door.question)} type="button">
              <Icon size={15} aria-hidden="true" />
              {door.title}
            </button>
          </li>
        );
      })}
    </ul>
  );

  if (reduceMotion) {
    return (
      <section className="spiral-static" aria-labelledby="spiral-heading">
        <span className="eyebrow">Doors you can open</span>
        <h2 id="spiral-heading">Tap a door to ask it</h2>
        {list}
      </section>
    );
  }

  return (
    <section className="action-spiral" aria-labelledby="spiral-heading">
      <div className="spiral-track" ref={trackRef}>
        <div className="spiral-stage">
          <div className="spiral-copy">
            <span className="eyebrow">Doors you can open</span>
            <h2 id="spiral-heading">Scroll to spin. Tap a door to ask it.</h2>
          </div>

          {/* Decorative for assistive tech: the same doors are in the list
            below, which keyboards and screen readers use. */}
          <div className="spiral-viewport" aria-hidden="true">
            <motion.div className="spiral-climb" style={{ y: climb }}>
              <motion.div className="spiral-helix" style={{ rotateY }}>
                {SPIRAL_DOORS.map((door, index) => {
                  const Icon = door.icon;
                  return (
                    <button
                      className="spiral-card"
                      key={door.title}
                      onClick={() => onPick(door.question)}
                      style={{
                        "--angle": `${index * STEP_DEGREES}deg`,
                        "--rise": index,
                      }}
                      tabIndex={-1}
                      type="button"
                    >
                      <span className="spiral-card-icon">
                        <Icon size={20} />
                      </span>
                      <span className="spiral-card-tag">{door.tag}</span>
                      <strong>{door.title}</strong>
                      <span className="spiral-card-ask">Ask →</span>
                    </button>
                  );
                })}
                <span className="spiral-axis" />
              </motion.div>
            </motion.div>
          </div>
        </div>
      </div>
      <div className="spiral-footer">{list}</div>
    </section>
  );
}
