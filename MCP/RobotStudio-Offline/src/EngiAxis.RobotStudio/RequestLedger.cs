using System;
using System.Collections.Generic;

namespace EngiAxis.RobotStudio
{
    // Never evict a mutation: its ID must not accidentally execute twice.
    internal sealed class RequestLedger
    {
        private sealed class Record
        {
            internal string Fingerprint;
            internal object Result;
        }

        private readonly Dictionary<string, Record> mutations = new Dictionary<string, Record>();
        private readonly int capacity;
        internal int Remaining => capacity - mutations.Count;

        internal RequestLedger(int capacity = 256)
        {
            this.capacity = capacity;
        }

        internal object Begin(string id, string fingerprint)
        {
            if (mutations.TryGetValue(id, out Record record))
            {
                if (record.Fingerprint != fingerprint)
                    throw new Fault("REQUEST_ID_CONFLICT", "Request ID has different arguments.");
                if (record.Result == null)
                    throw new Fault("REQUEST_PENDING", "Original request is still executing.");
                return record.Result;
            }
            if (mutations.Count >= capacity)
                throw new Fault("SESSION_LIMIT", "Mutation budget exhausted; stop/status remain available.");
            mutations.Add(id, new Record { Fingerprint = fingerprint });
            return null;
        }

        internal void Complete(string id, object result)
        {
            if (mutations.TryGetValue(id, out Record record))
                record.Result = result;
        }

        internal object Query(string id)
        {
            if (!mutations.TryGetValue(id, out Record record))
                throw new Fault("REQUEST_NOT_FOUND", "No mutation with this ID in this process.");
            if (record.Result == null)
                throw new Fault("REQUEST_PENDING", "Mutation is still executing.");
            return record.Result;
        }
    }

    public sealed class Fault : Exception
    {
        public string Code
        {
            get;
        }
        public Fault(string code, string message) : base(message) { Code = code; }
    }
}
