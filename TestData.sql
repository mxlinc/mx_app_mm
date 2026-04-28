-- Create schema mm
CREATE SCHEMA IF NOT EXISTS mm;

-- Use the mm schema
USE mm;

-- Create mm_folder table
CREATE TABLE IF NOT EXISTS mm.mm_folder (
    folder_id SERIAL PRIMARY KEY,
    folder VARCHAR(255) NOT NULL,
    student VARCHAR(255) NOT NULL,
    folder_token VARCHAR(255)
);

-- Create mm_work table
CREATE TABLE IF NOT EXISTS mm.mm_work (
    w_id SERIAL PRIMARY KEY,
    w_type VARCHAR(100),
    w_sub VARCHAR(100),
    w_topic VARCHAR(100),
    w_file VARCHAR(255),
    w_display VARCHAR(255)
);

-- Create mm_folder_work junction table
CREATE TABLE IF NOT EXISTS mm.mm_folder_work (
    w_id INT NOT NULL,
    folder_id INT NOT NULL,
    PRIMARY KEY (w_id, folder_id),
    FOREIGN KEY (w_id) REFERENCES mm.mm_work(w_id) ON DELETE CASCADE,
    FOREIGN KEY (folder_id) REFERENCES mm.mm_folder(folder_id) ON DELETE CASCADE
);

-- Insert test data into mm_folder
INSERT INTO mm.mm_folder (folder, student, folder_token) VALUES
('Tara', 'Edward', 'xxxx'),
('Tara', 'Philip', 'xxxx'),
('Alin', 'Alin', 'yyyy'),
('Anam', 'Alin', 'zzzz');

-- Insert test data into mm_work
INSERT INTO mm.mm_work (w_type, w_sub, w_topic, w_file, w_display) VALUES
('packs', 'math', '003-WP', 'WP-1', 'Word Problems - Part 1'),
('packs', 'math', '003-WP', 'WP-2', 'Word Problems - Part 2'),
('packs', 'math', '003-WP', 'WP-3', 'Word Problems - Part 3'),
('packs', 'math', '003-WP', 'WP-4', 'Word Problems - Part 4');

-- Insert test data into mm_folder_work (junction table)
INSERT INTO mm.mm_folder_work (w_id, folder_id) VALUES
(1, 1),  -- WP-1 assigned to Tara (Edward)
(2, 2),  -- WP-2 assigned to Tara (Philip)
(3, 3),  -- WP-3 assigned to Alin
(4, 4);  -- WP-4 assigned to Anam
