from app.database import db

class IncidentReport(db.Model):
	__tablename__ = 'incident_reports'

	# id int AUTO_INCREMENT PRIMARY KEY,
	id = db.Column(db.Integer, primary_key=True)
 
	# user_id int NOT NULL,
	# FOREIGN KEY (user_id) REFERENCES users(id),
	user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
	user = db.relationship('User', backref=db.backref('incident_reports', lazy=True))

	# reservation_id int NOT NULL,
	# FOREIGN KEY (reservation_id) REFERENCES reservations(id) unique,
	reservation_id = db.Column(db.Integer, db.ForeignKey('reservations.id'), nullable=False, unique=True)
	reservation = db.relationship('Reservation', back_populates='incident_report', uselist=False, foreign_keys=[reservation_id])

	# description varchar(500) NULL,
	description = db.Column(db.String(500), nullable=True)

	# photo_path varchar(255) NULL,
	photo_path = db.Column(db.String(255), nullable=True)

	# incident_type ENUM('Spot Occupied by Unauthorized Vehicle', 'Spot Blocked/Inaccessible', 'Other') NOT NULL,
	incident_type = db.Column(db.Enum('Spot Occupied by Unauthorized Vehicle', 'Spot Blocked/Inaccessible', 'Other'), nullable=False)

	# status ENUM('Open', 'In Progress', 'Resolved') NOT NULL DEFAULT 'Open',
	status = db.Column(db.Enum('Open', 'In Progress', 'Resolved'), nullable=False)

	# admin_notes varchar(500) NULL,
	admin_notes = db.Column(db.String(500), nullable=True)

	# replacement_reservation_id int NULL,
	# FOREIGN KEY (replacement_reservation_id) REFERENCES reservations(id),
	replacement_reservation_id = db.Column(db.Integer, db.ForeignKey('reservations.id'), nullable=True)
	replacement_reservation = db.relationship('Reservation', foreign_keys=[replacement_reservation_id])

 
 

	@classmethod
	def count_by_status(cls, reservation_ids):
		"""Number of incident reports per status for the given reservations."""
		if not reservation_ids:
			return {}
		rows = (
			db.session.query(cls.status, db.func.count(cls.id))
			.filter(cls.reservation_id.in_(reservation_ids))
			.group_by(cls.status)
			.all()
		)
		return dict(rows)
