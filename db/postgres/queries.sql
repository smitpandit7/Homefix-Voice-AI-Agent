-- Demo Query 1: Tomorrow's final schedule grouped/ordered by technician
SELECT
    t.full_name        AS technician,
    fs.visit_date,
    fs.slot_label,
    c.full_name        AS customer,
    v.appliance_type,
    v.problem_summary,
    v.address_landmark,
    fs.source_type,
    fs.decision_reason
FROM final_schedule fs
JOIN technicians t ON t.technician_id = fs.technician_id
JOIN customers   c ON c.customer_id   = fs.customer_id
JOIN visits      v ON v.visit_id      = fs.visit_id
WHERE fs.visit_date = '2026-12-31'
ORDER BY t.full_name, fs.slot_start;

-- Demo Query 2: Verify NO double-booking exists (should always return 0 rows)
SELECT
    technician_id,
    visit_date,
    slot_start,
    COUNT(*) AS bookings
FROM final_schedule
GROUP BY technician_id, visit_date, slot_start
HAVING COUNT(*) > 1;

-- Demo Query 3: Customers marked Do Not Call
SELECT customer_id, full_name, phone_number, do_not_call, dnd_reason
FROM customers
WHERE do_not_call = TRUE;
