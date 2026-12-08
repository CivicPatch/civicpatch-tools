import { useState, useEffect } from "haunted";
import { AS_OF_PARAM } from "../schemas/membership-period.ts";

// `asOf` ("YYYY-MM-DD") reads the roster as it stood that day; null reads today's.
function peopleUrl(jurisdiction_ocdid, asOf) {
  const query = new URLSearchParams({ jurisdiction_ocdid });
  if (asOf !== null) query.set(AS_OF_PARAM, asOf);
  return `/api/v1/people?${query}`;
}

export function usePeople(jurisdiction_ocdid, asOf) {
  const [people, setPeople] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);

  const refetch = async () => {
    if (!jurisdiction_ocdid) {
      setIsLoading(false);
      return;
    }

    setIsLoading(true);
    setError(null);

    try {
      const response = await fetch(
        peopleUrl(jurisdiction_ocdid, asOf),
      );

      if (!response.ok) {
        throw new Error(`Failed to fetch people: ${response.statusText}`);
      }

      const result = await response.json();
      setPeople(result.data);
    } catch (err) {
      setError(err.message);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    let cancelled = false;

    async function fetchData() {
      if (!jurisdiction_ocdid) {
        setIsLoading(false);
        return;
      }

      setIsLoading(true);
      setError(null);

      try {
        const response = await fetch(
          peopleUrl(jurisdiction_ocdid, asOf),
        );

        if (!response.ok) {
          throw new Error(`Failed to fetch people: ${response.statusText}`);
        }

        const result = await response.json();

        if (!cancelled) {
          setPeople(result.data);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.message);
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }
    }

    fetchData();

    return () => {
      cancelled = true;
    };
  }, [jurisdiction_ocdid, asOf]);

  return { people, isLoading, error, refetch };
}
