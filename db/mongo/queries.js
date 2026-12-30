// MongoDB initialization & demo queries for Voice AI Agent
db = db.getSiblingDB("repair_agent_db");

db.createCollection("call_logs");
db.call_logs.createIndex({ visit_id: 1, created_at: -1 });
db.call_logs.createIndex({ sent_to_human: 1, urgency: 1 });
db.call_logs.createIndex({ customer_phone: 1 });

// Demo Query: Find all cases sent to a human (urgent, ambiguous, RAG miss, etc.)
// Run in mongosh:
// db.call_logs.find(
//   { sent_to_human: true },
//   {
//     _id: 0,
//     case_id: 1,
//     customer_name: 1,
//     call_outcome: 1,
//     urgency: 1,
//     human_handoff_reason: 1,
//     "decision.reason": 1,
//     created_at: 1
//   }
// ).sort({ created_at: -1 });
