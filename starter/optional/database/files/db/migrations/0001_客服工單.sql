-- 示範：軟體公司的客服工單系統。每個客戶（公司）只看得到自己的工單。
CREATE TABLE plans (
    name text PRIMARY KEY,
    seats integer NOT NULL
);

CREATE TABLE customers (
    id uuid PRIMARY KEY,
    name text NOT NULL,
    plan text NOT NULL REFERENCES plans (name)
);

CREATE TABLE tickets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id uuid NOT NULL REFERENCES customers (id),
    title text NOT NULL,
    owner text                       -- 誰接走了這張工單，還沒有人接就是空的
);

-- 留言沒有客戶欄位，跟著工單分客戶
CREATE TABLE comments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id bigint NOT NULL REFERENCES tickets (id),
    words text NOT NULL
);

INSERT INTO plans (name, seats) VALUES ('基本', 5), ('專業', 50);

-- 客戶隔離：程式連上以後先設定 app.tenant_id，只碰得到那個客戶的資料；沒有設定就什麼都看不到
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
ALTER TABLE comments ENABLE ROW LEVEL SECURITY;
CREATE POLICY only_mine ON customers
    USING (id = nullif(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY only_mine ON tickets
    USING (customer_id = nullif(current_setting('app.tenant_id', true), '')::uuid);
CREATE POLICY only_mine ON comments               -- 看得到那張工單，才碰得到它的留言
    USING (EXISTS (SELECT 1 FROM tickets WHERE tickets.id = comments.ticket_id));

-- 程式用的帳號只給需要的權限
GRANT SELECT ON plans TO app_user;
GRANT SELECT, UPDATE ON customers TO app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON tickets, comments TO app_user;
