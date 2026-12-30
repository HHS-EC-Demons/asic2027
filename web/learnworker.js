// writes a language down from what our chip heard, in a worker of its own since nobody can stop this part of our page from outside
import { learn, Unknown } from "./learn/learn.js";

onmessage = ({ data }) => {
  try {
    postMessage({ learned: learn(data) });
  } catch (e) {
    postMessage(e instanceof Unknown ? { unknown: e.message } : { error: e.message });
  }
};
