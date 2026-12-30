-- Seed data for tomorrow's scenario: 3 technicians, 10 booked visits, 4 waiting list customers
-- Safe to run once after schema.sql.

INSERT INTO technicians (full_name, phone_number, skills, max_daily_visits) VALUES
    ('Rajesh Sharma', '+91-9000000101', ARRAY['AC', 'Refrigerator', 'Washing Machine'], 4),
    ('Imran Khan',    '+91-9000000102', ARRAY['Washing Machine', 'Microwave', 'Geyser', 'RO Purifier'], 4),
    ('Suresh Verma',  '+91-9000000103', ARRAY['AC', 'Refrigerator', 'Dishwasher', 'Microwave'], 4)
ON CONFLICT (phone_number) DO NOTHING;

-- 10 booked customers + 4 waiting list customers
INSERT INTO customers (full_name, phone_number, preferred_lang, address_landmark) VALUES
    ('Aarav Mehta',      '+91-9810000001', 'en',       'Near Metro Gate 2, Indiranagar'),
    ('Priya Nair',       '+91-9810000002', 'hi',       'Shiv Mandir ke saamne, Sector 14'),
    ('Rohan Kulkarni',   '+91-9810000003', 'en',       'Opposite City Mall, Baner'),
    ('Sunita Devi',      '+91-9810000004', 'hi',       'PNB Bank ke paas, Civil Lines'),
    ('Vikram Singh',     '+91-9810000005', 'hinglish', 'Behind Apollo Pharmacy, Malviya Nagar'),
    ('Neha Gupta',       '+91-9810000006', 'en',       'Near Green Park Clubhouse'),
    ('Karan Malhotra',   '+91-9810000007', 'en',       'Next to Reliance Fresh, Powai'),
    ('Ananya Iyer',      '+91-9810000008', 'en',       'Near SBI ATM, Adyar'),
    ('Deepak Joshi',     '+91-9810000009', 'hinglish', 'Petrol pump ke peeche, Kothrud'),
    ('Meera Kapoor',     '+91-9810000010', 'en',       'Near Lotus Hospital, Koramangala'),
    -- Waiting list customers (4)
    ('Arjun Patel',      '+91-9820000001', 'en',       'Near Navrangpura Bus Stand'),
    ('Pooja Verma',      '+91-9820000002', 'hi',       'Hanuman Chowk ke paas, Vaishali Nagar'),
    ('Siddharth Rao',    '+91-9820000003', 'en',       'Beside Central Library, Jayanagar'),
    ('Kavita Yadav',     '+91-9820000004', 'hi',       'Old Post Office ke saamne, Gomti Nagar')
ON CONFLICT (phone_number) DO NOTHING;

-- 10 booked visits for service date 2026-12-31
INSERT INTO visits (customer_id, visit_date, requested_slot, appliance_type, problem_summary, address_landmark, status)
SELECT c.customer_id, '2026-12-31'::DATE, v.requested_slot, v.appliance_type, v.problem_summary, c.address_landmark, 'pending_confirmation'
FROM (VALUES
    ('+91-9810000001', '09:00-11:00', 'AC',              'AC not cooling properly'),
    ('+91-9810000002', '09:00-11:00', 'Washing Machine', 'Spin drum making noise'),
    ('+91-9810000003', '09:00-11:00', 'Refrigerator',    'Fridge cooling low'),
    ('+91-9810000004', '11:00-13:00', 'Microwave',       'Turntable not rotating'),
    ('+91-9810000005', '11:00-13:00', 'Geyser',          'Water heating slowly'),
    ('+91-9810000006', '11:00-13:00', 'AC',              'Water dripping from indoor unit'),
    ('+91-9810000007', '14:00-16:00', 'Refrigerator',    'Ice buildup in freezer'),
    ('+91-9810000008', '14:00-16:00', 'Washing Machine', 'Water drain blocked'),
    ('+91-9810000009', '16:00-18:00', 'RO Purifier',     'Low water flow'),
    ('+91-9810000010', '16:00-18:00', 'Dishwasher',      'Door latch issue')
) AS v(phone_number, requested_slot, appliance_type, problem_summary)
JOIN customers c ON c.phone_number = v.phone_number;

-- 4 waiting list entries
INSERT INTO waiting_list (customer_id, visit_date, preferred_slot, appliance_type, problem_summary, address_landmark, priority)
SELECT c.customer_id, '2026-12-31'::DATE, w.preferred_slot, w.appliance_type, w.problem_summary, c.address_landmark, w.priority
FROM (VALUES
    ('+91-9820000001', '09:00-11:00', 'AC',              'Annual service and filter wash', 1),
    ('+91-9820000002', '11:00-13:00', 'Washing Machine', 'Machine vibrating heavily',      2),
    ('+91-9820000003', '14:00-16:00', 'Refrigerator',    'Door gasket replacement',        3),
    ('+91-9820000004', '16:00-18:00', 'Microwave',       'Heating stopped suddenly',       4)
) AS w(phone_number, preferred_slot, appliance_type, problem_summary, priority)
JOIN customers c ON c.phone_number = w.phone_number;
